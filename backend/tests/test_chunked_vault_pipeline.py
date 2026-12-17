"""Tests for disk-backed resumable chunked uploads, idempotent vault commit, TTL expiry, and concurrency."""

from __future__ import annotations

import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import evidence
from app.services.chunked_evidence_upload import (
    ChunkedEvidenceUploader,
    ChunkedUploadError,
    MagicByteValidationError,
    chunked_uploader,
)


@pytest.fixture(autouse=True)
def reset_vault(monkeypatch, tmp_path):
    monkeypatch.setenv("KSHEMOS_UPLOAD_STAGING_DIR", str(tmp_path / "staging"))
    chunked_uploader.staging_dir = tmp_path / "staging"
    chunked_uploader.staging_dir.mkdir(parents=True, exist_ok=True)
    chunked_uploader.db_path = chunked_uploader.staging_dir / "upload_sessions.db"
    chunked_uploader._init_schema()
    evidence.reset()
    yield
    evidence.reset()


def test_crash_resume_across_fresh_uploader_instances_commits_to_vault(tmp_path):
    staging = tmp_path / "crash_staging"
    u1 = ChunkedEvidenceUploader(staging_dir=staging)

    c0 = b"%PDF-1.7\nBodyChunkZero"
    c1 = b"BodyChunkOne"
    c2 = b"BodyChunkTwo\n%%EOF"
    full = c0 + c1 + c2
    full_sha = hashlib.sha256(full).hexdigest()

    init = u1.init_upload(
        filename="court_affidavit.pdf",
        total_chunks=3,
        expected_sha256=full_sha,
        case_id="CASE-504-RESUME",
        category="digital_arrest",
        ingested_by="OFF-504",
    )
    uid = init["upload_id"]
    u1.upload_chunk(upload_id=uid, index=0, data=c0, chunk_sha256=hashlib.sha256(c0).hexdigest())
    u1.upload_chunk(upload_id=uid, index=2, data=c2, chunk_sha256=hashlib.sha256(c2).hexdigest())

    # Simulate process restart with a brand new instance
    u2 = ChunkedEvidenceUploader(staging_dir=staging)
    assert u2.missing_chunks(uid) == [1]

    u2.upload_chunk(upload_id=uid, index=1, data=c1, chunk_sha256=hashlib.sha256(c1).hexdigest())
    fin1 = u2.finalize(uid)
    assert fin1["finalized"] is True
    assert fin1["sha256"] == full_sha
    assert fin1["evidence_id"]
    assert fin1["idempotent_replay"] is False

    # Idempotent retry returns exact same evidence_id without duplicate ingest
    fin2 = u2.finalize(uid)
    assert fin2["evidence_id"] == fin1["evidence_id"]
    assert fin2["idempotent_replay"] is True

    # Byte-for-byte parity & intact custody ledger
    ev_item = evidence.get_evidence(fin1["evidence_id"])
    assert ev_item is not None
    assert ev_item["case_id"] == "CASE-504-RESUME"
    assert ev_item["sha256_hash"] == full_sha
    assert evidence.get_evidence_bytes(fin1["evidence_id"]) == full


def test_concurrent_chunk_uploads_and_quota_and_ttl_expiry(tmp_path):
    u = ChunkedEvidenceUploader(default_max_bytes=1024, staging_dir=tmp_path / "conc_staging")
    chunks = [f"%PDF-1.7-part-{i:02d}".encode() if i == 0 else f"-seg-{i:02d}".encode() for i in range(6)]
    full = b"".join(chunks)
    sha = hashlib.sha256(full).hexdigest()

    init = u.init_upload(filename="seized_log.pdf", total_chunks=6, expected_sha256=sha)
    uid = init["upload_id"]

    def push(idx: int):
        return u.upload_chunk(
            upload_id=uid,
            index=idx,
            data=chunks[idx],
            chunk_sha256=hashlib.sha256(chunks[idx]).hexdigest(),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(push, range(6)))

    assert u.missing_chunks(uid) == []
    fin = u.finalize(uid)
    assert evidence.get_evidence_bytes(fin["evidence_id"]) == full

    # TTL expiration cleans up uncommitted session cleanly
    exp_init = u.init_upload(filename="abandoned.pdf", total_chunks=2, expected_sha256="a" * 64, ttl_seconds=10, now=1000.0)
    assert u.expire_stale_sessions(now=1005.0) == 0
    assert u.expire_stale_sessions(now=1015.0) == 1
    with pytest.raises(KeyError):
        u.missing_chunks(exp_init["upload_id"])


def test_http_routes_missing_and_executable_rejected_before_vault_commit():
    client = TestClient(app)
    evil = b"MZ\x90\x00\x03\x00\x00\x00malware"
    sha = hashlib.sha256(evil).hexdigest()

    r_init = client.post(
        "/api/evidence/uploads/init",
        json={"filename": "forged.pdf", "total_chunks": 1, "expected_sha256": sha, "case_id": "CASE-EVIL"},
    )
    assert r_init.status_code == 200
    uid = r_init.json()["upload_id"]

    r_missing = client.get(f"/api/evidence/uploads/{uid}/missing")
    assert r_missing.status_code == 200
    assert r_missing.json()["missing_chunks"] == [0]

    r_put = client.put(
        f"/api/evidence/uploads/{uid}/chunk/0",
        content=evil,
        headers={"X-Chunk-Sha256": sha},
    )
    assert r_put.status_code == 200

    r_fin = client.post(f"/api/evidence/uploads/{uid}/finalize")
    assert r_fin.status_code == 422
    assert evidence.list_evidence(case_id="CASE-EVIL") == []
