"""Content-addressed blob storage for durable digital evidence bytes."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

_SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")


class EvidenceStorageError(RuntimeError):
    """Base error for content-addressed evidence storage operations."""


class EvidenceBlobMissingError(EvidenceStorageError):
    """Raised when an expected content-addressed blob does not exist in storage."""


class EvidenceBlobCorruptedError(EvidenceStorageError):
    """Raised when stored blob bytes fail SHA-256 verification against their key."""

    def __init__(
        self,
        message: str,
        *,
        expected_sha256: str = "",
        actual_sha256: str = "",
    ) -> None:
        super().__init__(message)
        self.expected_sha256 = expected_sha256
        self.actual_sha256 = actual_sha256


class EvidenceBlobAccessError(EvidenceStorageError):
    """Raised when a blob cannot be read or written due to storage/OS errors."""


@dataclass(frozen=True)
class StoredBlobInfo:
    sha256: str
    storage_key: str
    size_bytes: int
    created_new: bool


class BlobStore(Protocol):
    tmp_dir: Path

    def storage_key(self, sha256: str) -> str: ...

    def exists(self, sha256: str) -> bool: ...

    def put_bytes(self, sha256: str, content: bytes) -> StoredBlobInfo: ...

    def read_bytes(
        self, sha256: str, expected_sha256: str | None = None
    ) -> bytes: ...

    def delete_blob(self, sha256: str) -> bool: ...

    def cleanup_stale_staging(self, min_age_seconds: float = 0.0) -> int: ...

    def list_blob_hashes(self) -> set[str]: ...


def default_storage_root() -> Path:
    configured = (
        os.getenv("EVIDENCE_STORAGE_DIR")
        or os.getenv("KSHEMOS_EVIDENCE_DIR")
        or ""
    ).strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[2] / "data" / "evidence_blobs"


def validate_sha256_key(sha256: str) -> str:
    """Validate and normalize a 64-character hexadecimal SHA-256 storage key."""
    if not isinstance(sha256, str) or not _SHA256_HEX_RE.fullmatch(sha256):
        raise ValueError(
            f"Invalid SHA-256 storage key: expected 64 hex characters, got {sha256!r}."
        )
    return sha256.lower()


class LocalContentAddressedBlobStore:
    """Filesystem-backed content-addressed store keyed by lowercase SHA-256 digest."""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self.root_dir = (
            Path(root_dir) if root_dir is not None else default_storage_root()
        )
        self.blobs_dir = self.root_dir / "blobs"
        self.tmp_dir = self.root_dir / ".tmp"
        self._io_lock = threading.RLock()

    def storage_key(self, sha256: str) -> str:
        norm = validate_sha256_key(sha256)
        return f"blobs/{norm[:2]}/{norm[2:4]}/{norm}"

    def _blob_path(self, sha256: str) -> Path:
        norm = validate_sha256_key(sha256)
        return self.blobs_dir / norm[:2] / norm[2:4] / norm

    def _ensure_directory(self, directory: Path, norm_sha: str) -> None:
        last_exc: OSError | None = None
        for attempt in range(4):
            if directory.is_dir():
                return
            try:
                directory.mkdir(parents=True, exist_ok=True)
                return
            except OSError as exc:
                if directory.is_dir():
                    return
                last_exc = exc
                if attempt < 3:
                    time.sleep(0.01 * (attempt + 1))
        raise EvidenceBlobAccessError(
            f"Failed to prepare blob storage directories for {norm_sha}: {last_exc}"
        ) from last_exc

    def exists(self, sha256: str) -> bool:
        return self._blob_path(sha256).is_file()

    def put_bytes(self, sha256: str, content: bytes) -> StoredBlobInfo:
        """Store raw evidence bytes under their SHA-256 digest atomically and without duplication."""
        norm_sha = validate_sha256_key(sha256)
        if not isinstance(content, (bytes, bytearray, memoryview)):
            raise TypeError(
                f"Expected bytes-like object, got {type(content).__name__}"
            )
        raw = bytes(content) if not isinstance(content, bytes) else content
        actual_sha = hashlib.sha256(raw).hexdigest()
        if not hmac.compare_digest(actual_sha, norm_sha):
            raise EvidenceBlobCorruptedError(
                f"Cannot store blob: digest mismatch (expected {norm_sha}, got {actual_sha}).",
                expected_sha256=norm_sha,
                actual_sha256=actual_sha,
            )

        storage_key = self.storage_key(norm_sha)
        target_path = self._blob_path(norm_sha)

        with self._io_lock:
            if target_path.exists():
                if not target_path.is_file():
                    raise EvidenceBlobAccessError(
                        f"Blob target path is not a regular file: {storage_key}"
                    )
                existing = self.read_bytes(norm_sha, expected_sha256=norm_sha)
                try:
                    os.utime(target_path, None)
                except OSError:
                    pass
                return StoredBlobInfo(
                    sha256=norm_sha,
                    storage_key=storage_key,
                    size_bytes=len(existing),
                    created_new=False,
                )

            for directory in (self.tmp_dir, target_path.parent):
                self._ensure_directory(directory, norm_sha)

            tmp_path = self.tmp_dir / f".{norm_sha}.{uuid.uuid4().hex}.tmp"
            try:
                with open(tmp_path, "wb") as handle:
                    view = memoryview(raw)
                    chunk_size = 1024 * 1024
                    for offset in range(0, len(view), chunk_size):
                        handle.write(view[offset : offset + chunk_size])
                    handle.flush()
                    os.fsync(handle.fileno())
                if target_path.exists():
                    existing = self.read_bytes(norm_sha, expected_sha256=norm_sha)
                    return StoredBlobInfo(
                        sha256=norm_sha,
                        storage_key=storage_key,
                        size_bytes=len(existing),
                        created_new=False,
                    )
                os.replace(tmp_path, target_path)
            except EvidenceStorageError:
                raise
            except OSError as exc:
                if target_path.is_file():
                    existing = self.read_bytes(norm_sha, expected_sha256=norm_sha)
                    return StoredBlobInfo(
                        sha256=norm_sha,
                        storage_key=storage_key,
                        size_bytes=len(existing),
                        created_new=False,
                    )
                raise EvidenceBlobAccessError(
                    f"Failed to write evidence blob {norm_sha}: {exc}"
                ) from exc
            finally:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass

            return StoredBlobInfo(
                sha256=norm_sha,
                storage_key=storage_key,
                size_bytes=len(raw),
                created_new=True,
            )

    def read_bytes(
        self, sha256: str, expected_sha256: str | None = None
    ) -> bytes:
        """Read stored bytes and verify SHA-256 integrity."""
        norm = validate_sha256_key(sha256)
        norm_expected = (
            validate_sha256_key(expected_sha256)
            if expected_sha256 is not None
            else norm
        )
        path = self._blob_path(norm)

        if not path.exists():
            raise EvidenceBlobMissingError(
                f"Evidence blob missing for digest {norm}."
            )
        if not path.is_file():
            raise EvidenceBlobAccessError(
                f"Evidence blob path is inaccessible or not a file for digest {norm}."
            )

        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError as exc:
            raise EvidenceBlobAccessError(
                f"Failed to read evidence blob for digest {norm}: {exc}"
            ) from exc

        actual = hashlib.sha256(data).hexdigest()
        if not hmac.compare_digest(actual, norm_expected):
            raise EvidenceBlobCorruptedError(
                f"Corrupted evidence blob for digest {norm_expected}: calculated {actual}.",
                expected_sha256=norm_expected,
                actual_sha256=actual,
            )

        return data

    def delete_blob(self, sha256: str) -> bool:
        """Delete a blob file if present. Callers must verify zero DB references first."""
        norm = validate_sha256_key(sha256)
        path = self._blob_path(norm)
        with self._io_lock:
            if not path.exists():
                return False
            try:
                path.unlink()
            except OSError as exc:
                raise EvidenceBlobAccessError(
                    f"Failed to delete blob {norm}: {exc}"
                ) from exc
            self._prune_empty_parents(path.parent)
            return True

    def _prune_empty_parents(self, directory: Path) -> None:
        for current in (directory, directory.parent):
            if current == self.blobs_dir or current == self.root_dir:
                break
            try:
                if current.exists() and current.is_dir() and not any(current.iterdir()):
                    current.rmdir()
            except OSError:
                break

    def cleanup_stale_staging(self, min_age_seconds: float = 0.0) -> int:
        if not self.tmp_dir.exists():
            return 0
        now = time.time()
        removed = 0
        with self._io_lock:
            for path in list(self.tmp_dir.iterdir()):
                if not path.is_file():
                    continue
                try:
                    if min_age_seconds > 0 and (now - path.stat().st_mtime) < min_age_seconds:
                        continue
                    path.unlink()
                    removed += 1
                except OSError:
                    continue
        return removed

    def list_blob_hashes(self) -> set[str]:
        if not self.blobs_dir.exists():
            return set()
        hashes: set[str] = set()
        for path in self.blobs_dir.rglob("*"):
            if path.is_file() and _SHA256_HEX_RE.fullmatch(path.name):
                hashes.add(path.name.lower())
        return hashes

    def list_blobs_with_mtime(self) -> dict[str, float]:
        if not self.blobs_dir.exists():
            return {}
        result: dict[str, float] = {}
        for path in self.blobs_dir.rglob("*"):
            if path.is_file() and _SHA256_HEX_RE.fullmatch(path.name):
                try:
                    result[path.name.lower()] = path.stat().st_mtime
                except OSError:
                    result[path.name.lower()] = 0.0
        return result
