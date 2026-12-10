"""Streaming chunked evidence uploader with resumable checksums & magic-byte MIME gate."""

from __future__ import annotations

import hashlib
import threading
import uuid
from dataclasses import dataclass, field


class ChunkedUploadError(Exception):
    """Base error for chunked evidence uploads."""


class ChecksumMismatchError(ChunkedUploadError):
    """Raised when a chunk or composite SHA-256 checksum does not match."""


class MagicByteValidationError(ChunkedUploadError):
    """Raised when magic bytes indicate a spoofed extension or executable payload."""


MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    ".pdf": (b"%PDF-",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".wav": (b"RIFF",),
}

EXECUTABLE_SIGNATURES: tuple[bytes, ...] = (
    b"\x7fELF",
    b"MZ",
    b"#!",
    b"\xcf\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
)


def validate_magic_bytes(filename: str, data: bytes) -> None:
    """Reject executable headers and verify extension matches magic-byte signature."""
    for sig in EXECUTABLE_SIGNATURES:
        if data.startswith(sig):
            raise MagicByteValidationError("Executable or script signature blocked")

    lower = filename.lower()
    for ext, allowed_sigs in MAGIC_SIGNATURES.items():
        if lower.endswith(ext):
            if not any(data.startswith(sig) for sig in allowed_sigs):
                raise MagicByteValidationError(f"Magic bytes do not match {ext} extension")
            return


@dataclass
class UploadSession:
    upload_id: str
    filename: str
    total_chunks: int
    expected_sha256: str
    max_bytes: int
    chunks: dict[int, bytes] = field(default_factory=dict)
    total_received_bytes: int = 0
    finalized: bool = False


class ChunkedEvidenceUploader:
    """Manages resumable chunked evidence uploads with SHA-256 and magic-byte verification."""

    def __init__(self, default_max_bytes: int = 10_485_760) -> None:
        self.default_max_bytes = default_max_bytes
        self._lock = threading.RLock()
        self._sessions: dict[str, UploadSession] = {}

    def init_upload(
        self,
        *,
        filename: str,
        total_chunks: int,
        expected_sha256: str,
        max_bytes: int | None = None,
    ) -> dict:
        if total_chunks < 1:
            raise ChunkedUploadError("total_chunks must be >= 1")
        upload_id = str(uuid.uuid4())
        session = UploadSession(
            upload_id=upload_id,
            filename=filename,
            total_chunks=total_chunks,
            expected_sha256=expected_sha256.lower().strip(),
            max_bytes=max_bytes or self.default_max_bytes,
        )
        with self._lock:
            self._sessions[upload_id] = session
        return {
            "upload_id": upload_id,
            "filename": filename,
            "total_chunks": total_chunks,
            "max_bytes": session.max_bytes,
        }

    def upload_chunk(
        self,
        *,
        upload_id: str,
        index: int,
        data: bytes,
        chunk_sha256: str,
    ) -> dict:
        actual_hash = hashlib.sha256(data).hexdigest()
        if actual_hash != chunk_sha256.lower().strip():
            raise ChecksumMismatchError(
                f"Chunk {index} SHA-256 mismatch: expected {chunk_sha256}, got {actual_hash}"
            )

        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None:
                raise KeyError(f"Unknown upload_id: {upload_id}")
            if index < 0 or index >= session.total_chunks:
                raise ChunkedUploadError(f"Chunk index {index} out of range")

            prev_len = len(session.chunks.get(index, b""))
            projected = session.total_received_bytes - prev_len + len(data)
            if projected > session.max_bytes:
                raise ChunkedUploadError("Upload exceeds max_bytes quota")

            session.chunks[index] = data
            session.total_received_bytes = projected
            missing = [i for i in range(session.total_chunks) if i not in session.chunks]
            return {
                "upload_id": upload_id,
                "chunk_index": index,
                "chunk_sha256": actual_hash,
                "missing_chunks": missing,
            }

    def missing_chunks(self, upload_id: str) -> list[int]:
        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None:
                raise KeyError(f"Unknown upload_id: {upload_id}")
            return [i for i in range(session.total_chunks) if i not in session.chunks]

    def finalize(self, upload_id: str) -> dict:
        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None:
                raise KeyError(f"Unknown upload_id: {upload_id}")
            missing = [i for i in range(session.total_chunks) if i not in session.chunks]
            if missing:
                raise ChunkedUploadError(f"Missing chunks: {missing}")

            assembled = b"".join(session.chunks[i] for i in range(session.total_chunks))
            composite_sha = hashlib.sha256(assembled).hexdigest()
            if composite_sha != session.expected_sha256:
                raise ChecksumMismatchError(
                    f"Composite SHA-256 mismatch: expected {session.expected_sha256}, got {composite_sha}"
                )

            validate_magic_bytes(session.filename, assembled)
            session.finalized = True
            return {
                "upload_id": upload_id,
                "filename": session.filename,
                "size_bytes": len(assembled),
                "sha256": composite_sha,
                "finalized": True,
            }


chunked_uploader = ChunkedEvidenceUploader()
