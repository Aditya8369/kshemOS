"""Disk-backed resumable chunked evidence uploader with streaming checksums, magic-byte gate, and vault commit."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.services import evidence as evidence_service


class ChunkedUploadError(Exception):
    """Base error for chunked evidence uploads."""


class ChecksumMismatchError(ChunkedUploadError):
    """Raised when a chunk or composite SHA-256 checksum does not match."""


class MagicByteValidationError(ChunkedUploadError):
    """Raised when magic bytes indicate a spoofed extension or executable payload."""


class QuotaExceededError(ChunkedUploadError):
    """Raised when a per-file or per-case upload byte quota is exceeded."""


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
    case_id: str = "CASE-CHUNKED-UPLOAD"
    incident_id: str | None = None
    category: str = "other"
    title: str | None = None
    ingested_by: str = "OFF-VAULT-UPLOAD"
    officer_name: str = "Evidence Officer"
    mime_type: str = "application/octet-stream"
    chunk_sizes: dict[int, int] = field(default_factory=dict)
    chunk_hashes: dict[int, str] = field(default_factory=dict)
    total_received_bytes: int = 0
    finalized: bool = False
    evidence_id: str | None = None
    expires_at: float = 0.0


class ChunkedEvidenceUploader:
    """Disk-backed resumable chunked uploader with streaming SHA-256 and atomic vault commit."""

    def __init__(
        self,
        default_max_bytes: int = 10_485_760,
        staging_dir: str | Path | None = None,
        default_ttl_seconds: int = 86_400,
        default_case_max_bytes: int = 52_428_800,
    ) -> None:
        self.default_max_bytes = default_max_bytes
        self.default_case_max_bytes = max(default_max_bytes, default_case_max_bytes)
        self.default_ttl_seconds = max(1, default_ttl_seconds)
        base_dir = staging_dir or os.getenv(
            "KSHEMOS_UPLOAD_STAGING_DIR",
            str(Path(tempfile.gettempdir()) / "kshemos_chunk_uploads"),
        )
        self.staging_dir = Path(base_dir)
        self.staging_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.staging_dir / "upload_sessions.db"
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        return conn

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS upload_sessions (
                    upload_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    total_chunks INTEGER NOT NULL,
                    expected_sha256 TEXT NOT NULL,
                    max_bytes INTEGER NOT NULL,
                    case_id TEXT NOT NULL,
                    incident_id TEXT,
                    category TEXT NOT NULL,
                    title TEXT,
                    ingested_by TEXT NOT NULL,
                    officer_name TEXT NOT NULL,
                    mime_type TEXT NOT NULL,
                    chunk_sizes_json TEXT NOT NULL,
                    chunk_hashes_json TEXT NOT NULL DEFAULT '{}',
                    total_received_bytes INTEGER NOT NULL DEFAULT 0,
                    finalized INTEGER NOT NULL DEFAULT 0,
                    evidence_id TEXT,
                    expires_at REAL NOT NULL,
                    created_at REAL NOT NULL
                );
                """
            )
            cols = {
                row[1]
                for row in conn.execute("PRAGMA table_info(upload_sessions);").fetchall()
            }
            if "chunk_hashes_json" not in cols:
                conn.execute(
                    "ALTER TABLE upload_sessions ADD COLUMN chunk_hashes_json TEXT NOT NULL DEFAULT '{}';"
                )
        finally:
            conn.close()

    def _row_to_session(self, row: tuple[Any, ...]) -> UploadSession:
        raw_sizes = json.loads(row[12] or "{}")
        raw_hashes = json.loads(row[17] or "{}") if len(row) > 17 else {}
        return UploadSession(
            upload_id=row[0],
            filename=row[1],
            total_chunks=int(row[2]),
            expected_sha256=row[3],
            max_bytes=int(row[4]),
            case_id=row[5],
            incident_id=row[6],
            category=row[7],
            title=row[8],
            ingested_by=row[9],
            officer_name=row[10],
            mime_type=row[11],
            chunk_sizes={int(k): int(v) for k, v in raw_sizes.items()},
            chunk_hashes={int(k): str(v) for k, v in raw_hashes.items()},
            total_received_bytes=int(row[13]),
            finalized=bool(row[14]),
            evidence_id=row[15],
            expires_at=float(row[16]),
        )

    def _load_session(self, conn: sqlite3.Connection, upload_id: str) -> UploadSession:
        row = conn.execute(
            """
            SELECT upload_id, filename, total_chunks, expected_sha256, max_bytes,
                   case_id, incident_id, category, title, ingested_by, officer_name,
                   mime_type, chunk_sizes_json, total_received_bytes, finalized,
                   evidence_id, expires_at, chunk_hashes_json
            FROM upload_sessions WHERE upload_id = ?;
            """,
            (upload_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Unknown upload_id: {upload_id}")
        return self._row_to_session(row)

    def _part_path(self, upload_id: str, index: int) -> Path:
        return self.staging_dir / upload_id / f"part_{index}.bin"

    def init_upload(
        self,
        *,
        filename: str,
        total_chunks: int,
        expected_sha256: str,
        max_bytes: int | None = None,
        case_id: str = "CASE-CHUNKED-UPLOAD",
        incident_id: str | None = None,
        category: str = "other",
        title: str | None = None,
        ingested_by: str = "OFF-VAULT-UPLOAD",
        officer_name: str = "Evidence Officer",
        mime_type: str = "application/octet-stream",
        ttl_seconds: int | None = None,
        now: float | None = None,
    ) -> dict:
        if total_chunks < 1:
            raise ChunkedUploadError("total_chunks must be >= 1")
        t = time.time() if now is None else float(now)
        ttl = self.default_ttl_seconds if ttl_seconds is None else max(1, int(ttl_seconds))
        upload_id = str(uuid.uuid4())
        resolved_max = max_bytes if max_bytes is not None else self.default_max_bytes
        if resolved_max < 1:
            raise ChunkedUploadError("max_bytes must be >= 1")
        if resolved_max > self.default_max_bytes:
            raise QuotaExceededError(
                f"Requested max_bytes ({resolved_max}) exceeds server limit ({self.default_max_bytes})"
            )
        norm_sha = expected_sha256.lower().strip()

        (self.staging_dir / upload_id).mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            case_used_row = conn.execute(
                "SELECT COALESCE(SUM(total_received_bytes), 0) FROM upload_sessions WHERE case_id = ?;",
                (case_id,),
            ).fetchone()
            case_used = int(case_used_row[0]) if case_used_row else 0
            if case_used >= self.default_case_max_bytes:
                conn.execute("ROLLBACK;")
                shutil.rmtree(self.staging_dir / upload_id, ignore_errors=True)
                raise QuotaExceededError(
                    f"Case '{case_id}' has reached upload quota ({self.default_case_max_bytes} bytes)"
                )
            conn.execute(
                """
                INSERT INTO upload_sessions (
                    upload_id, filename, total_chunks, expected_sha256, max_bytes,
                    case_id, incident_id, category, title, ingested_by, officer_name,
                    mime_type, chunk_sizes_json, chunk_hashes_json, total_received_bytes, finalized,
                    evidence_id, expires_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '{}', '{}', 0, 0, NULL, ?, ?);
                """,
                (
                    upload_id,
                    filename,
                    total_chunks,
                    norm_sha,
                    resolved_max,
                    case_id,
                    incident_id,
                    category,
                    title,
                    ingested_by,
                    officer_name,
                    mime_type,
                    t + ttl,
                    t,
                ),
            )
            conn.execute("COMMIT;")
        finally:
            conn.close()

        return {
            "upload_id": upload_id,
            "filename": filename,
            "total_chunks": total_chunks,
            "max_bytes": resolved_max,
            "case_id": case_id,
            "expires_at": t + ttl,
        }

    def upload_chunk(
        self,
        *,
        upload_id: str,
        index: int,
        data: bytes,
        chunk_sha256: str,
        now: float | None = None,
    ) -> dict:
        declared_hash = (chunk_sha256 or "").lower().strip()
        actual_hash = hashlib.sha256(data).hexdigest()
        if not hmac.compare_digest(actual_hash, declared_hash):
            raise ChecksumMismatchError(
                f"Chunk {index} SHA-256 mismatch: expected {declared_hash}, got {actual_hash}"
            )

        t = time.time() if now is None else float(now)

        # Enforce bounds, immutability on resume, and byte quotas BEFORE writing chunk bytes to disk
        with self._lock:
            conn = self._connect()
            try:
                session = self._load_session(conn, upload_id)
                case_used_row = conn.execute(
                    "SELECT COALESCE(SUM(total_received_bytes), 0) FROM upload_sessions WHERE case_id = ?;",
                    (session.case_id,),
                ).fetchone()
                case_used = int(case_used_row[0]) if case_used_row else 0
            finally:
                conn.close()

            if t > session.expires_at and not session.finalized:
                raise ChunkedUploadError(f"Upload session {upload_id} expired")
            if session.finalized:
                raise ChunkedUploadError(f"Upload session {upload_id} is already finalized")
            if index < 0 or index >= session.total_chunks:
                raise ChunkedUploadError(f"Chunk index {index} out of range")

            existing_hash = session.chunk_hashes.get(index)
            if existing_hash is not None:
                if hmac.compare_digest(existing_hash, actual_hash):
                    missing = [i for i in range(session.total_chunks) if i not in session.chunk_sizes]
                    return {
                        "upload_id": upload_id,
                        "chunk_index": index,
                        "chunk_sha256": actual_hash,
                        "missing_chunks": missing,
                        "idempotent_replay": True,
                    }
                raise ChecksumMismatchError(
                    f"Committed chunk {index} cannot be overwritten with different content"
                )

            prev_len = session.chunk_sizes.get(index, 0)
            projected = session.total_received_bytes - prev_len + len(data)
            if projected > session.max_bytes:
                raise QuotaExceededError("Upload exceeds max_bytes quota")
            projected_case = case_used - prev_len + len(data)
            if projected_case > self.default_case_max_bytes:
                raise QuotaExceededError(
                    f"Case '{session.case_id}' exceeds upload quota ({self.default_case_max_bytes} bytes)"
                )

            session_dir = self.staging_dir / upload_id
            session_dir.mkdir(parents=True, exist_ok=True)
            part_path = self._part_path(upload_id, index)
            tmp_path = session_dir / f".tmp_part_{index}_{uuid.uuid4().hex}"
            tmp_path.write_bytes(data)
            os.replace(tmp_path, part_path)

            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                session = self._load_session(conn, upload_id)
                case_used_row = conn.execute(
                    "SELECT COALESCE(SUM(total_received_bytes), 0) FROM upload_sessions WHERE case_id = ?;",
                    (session.case_id,),
                ).fetchone()
                case_used = int(case_used_row[0]) if case_used_row else 0
                prev_len = session.chunk_sizes.get(index, 0)
                projected = session.total_received_bytes - prev_len + len(data)
                if projected > session.max_bytes:
                    conn.execute("ROLLBACK;")
                    part_path.unlink(missing_ok=True)
                    raise QuotaExceededError("Upload exceeds max_bytes quota")
                if case_used - prev_len + len(data) > self.default_case_max_bytes:
                    conn.execute("ROLLBACK;")
                    part_path.unlink(missing_ok=True)
                    raise QuotaExceededError(
                        f"Case '{session.case_id}' exceeds upload quota ({self.default_case_max_bytes} bytes)"
                    )

                session.chunk_sizes[index] = len(data)
                session.chunk_hashes[index] = actual_hash
                conn.execute(
                    """
                    UPDATE upload_sessions
                    SET chunk_sizes_json = ?, chunk_hashes_json = ?, total_received_bytes = ?
                    WHERE upload_id = ?;
                    """,
                    (
                        json.dumps({str(k): v for k, v in session.chunk_sizes.items()}),
                        json.dumps({str(k): v for k, v in session.chunk_hashes.items()}),
                        projected,
                        upload_id,
                    ),
                )
                conn.execute("COMMIT;")
            finally:
                conn.close()

            missing = [i for i in range(session.total_chunks) if i not in session.chunk_sizes]
            return {
                "upload_id": upload_id,
                "chunk_index": index,
                "chunk_sha256": actual_hash,
                "missing_chunks": missing,
                "idempotent_replay": False,
            }

    def missing_chunks(self, upload_id: str) -> list[int]:
        with self._lock:
            conn = self._connect()
            try:
                session = self._load_session(conn, upload_id)
            finally:
                conn.close()
            return [i for i in range(session.total_chunks) if i not in session.chunk_sizes]

    def get_resume_status(self, upload_id: str) -> dict[str, Any]:
        """Return committed chunk indices, offsets, missing chunks, and quota status for resume."""
        with self._lock:
            conn = self._connect()
            try:
                session = self._load_session(conn, upload_id)
            finally:
                conn.close()
            uploaded = sorted(session.chunk_sizes.keys())
            missing = [i for i in range(session.total_chunks) if i not in session.chunk_sizes]
            return {
                "upload_id": upload_id,
                "total_chunks": session.total_chunks,
                "uploaded_chunks": uploaded,
                "missing_chunks": missing,
                "next_chunk_index": missing[0] if missing else None,
                "total_received_bytes": session.total_received_bytes,
                "max_bytes": session.max_bytes,
                "finalized": session.finalized,
            }

    def finalize(
        self,
        upload_id: str,
        *,
        commit_to_vault: bool = True,
        now: float | None = None,
    ) -> dict:
        t = time.time() if now is None else float(now)
        with self._lock:
            conn = self._connect()
            try:
                session = self._load_session(conn, upload_id)
            finally:
                conn.close()

            if session.finalized:
                return {
                    "upload_id": upload_id,
                    "filename": session.filename,
                    "size_bytes": session.total_received_bytes,
                    "sha256": session.expected_sha256,
                    "finalized": True,
                    "evidence_id": session.evidence_id,
                    "case_id": session.case_id,
                    "idempotent_replay": True,
                }

            if t > session.expires_at:
                raise ChunkedUploadError(f"Upload session {upload_id} expired")

            missing = [i for i in range(session.total_chunks) if i not in session.chunk_sizes]
            if missing:
                raise ChunkedUploadError(f"Missing chunks: {missing}")

            # Stream chunks sequentially from disk to verify magic bytes & composite SHA-256
            hasher = hashlib.sha256()
            header_buf = bytearray()
            total_size = 0
            chunks_buf = bytearray()
            for idx in range(session.total_chunks):
                part = self._part_path(upload_id, idx)
                if not part.exists():
                    raise ChunkedUploadError(f"Missing staged chunk part on disk for index {idx}")
                part_bytes = part.read_bytes()
                hasher.update(part_bytes)
                if len(header_buf) < 64:
                    header_buf.extend(part_bytes[: 64 - len(header_buf)])
                chunks_buf.extend(part_bytes)
                total_size += len(part_bytes)

            composite_sha = hasher.hexdigest()
            if composite_sha != session.expected_sha256:
                raise ChecksumMismatchError(
                    f"Composite SHA-256 mismatch: expected {session.expected_sha256}, got {composite_sha}"
                )

            validate_magic_bytes(session.filename, bytes(header_buf))

            evidence_id: str | None = None
            if commit_to_vault:
                ingested = evidence_service.ingest_evidence(
                    {
                        "case_id": session.case_id,
                        "incident_id": session.incident_id,
                        "title": session.title or f"Uploaded Evidence: {session.filename}",
                        "file_name": session.filename,
                        "mime_type": session.mime_type,
                        "category": session.category,
                        "source": "chunked_upload_pipeline",
                        "ingested_by": session.ingested_by,
                        "officer_name": session.officer_name,
                        "raw_content": bytes(chunks_buf),
                        "sha256_hash": composite_sha,
                        "file_size_bytes": total_size,
                    }
                )
                evidence_id = ingested["id"]

            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                conn.execute(
                    """
                    UPDATE upload_sessions
                    SET finalized = 1, evidence_id = ?
                    WHERE upload_id = ?;
                    """,
                    (evidence_id, upload_id),
                )
                conn.execute("COMMIT;")
            finally:
                conn.close()

            # Clean temporary part files after durable vault commit
            shutil.rmtree(self.staging_dir / upload_id, ignore_errors=True)

            return {
                "upload_id": upload_id,
                "filename": session.filename,
                "size_bytes": total_size,
                "sha256": composite_sha,
                "finalized": True,
                "evidence_id": evidence_id,
                "case_id": session.case_id,
                "idempotent_replay": False,
            }

    def expire_stale_sessions(self, now: float | None = None) -> int:
        """Delete expired uncommitted sessions and clean up staged chunk directories."""
        t = time.time() if now is None else float(now)
        with self._lock:
            conn = self._connect()
            try:
                conn.execute("BEGIN IMMEDIATE;")
                stale = conn.execute(
                    "SELECT upload_id FROM upload_sessions WHERE finalized = 0 AND expires_at <= ?;",
                    (t,),
                ).fetchall()
                stale_ids = [row[0] for row in stale]
                if stale_ids:
                    conn.execute(
                        "DELETE FROM upload_sessions WHERE finalized = 0 AND expires_at <= ?;",
                        (t,),
                    )
                conn.execute("COMMIT;")
            finally:
                conn.close()

            for uid in stale_ids:
                shutil.rmtree(self.staging_dir / uid, ignore_errors=True)
            return len(stale_ids)


chunked_uploader = ChunkedEvidenceUploader()
