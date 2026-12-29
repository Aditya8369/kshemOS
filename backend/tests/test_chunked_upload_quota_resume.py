"""Unit and API tests for chunked evidence upload quota enforcement & resume integrity (#962)."""

from __future__ import annotations

import hashlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import chunked_evidence
from app.services.chunked_evidence_upload import (
    ChecksumMismatchError,
    ChunkedEvidenceUploader,
    QuotaExceededError,
)


def test_per_file_and_per_case_quota_enforcement(tmp_path):
    uploader = ChunkedEvidenceUploader(
        default_max_bytes=100,
        default_case_max_bytes=120,
        staging_dir=tmp_path,
    )

    with pytest.raises(QuotaExceededError):
        uploader.init_upload(
            filename="huge.bin",
            total_chunks=1,
            expected_sha256="0" * 64,
            max_bytes=200,
        )

    c0 = b"%PDF-" + b"a" * 55
    sha0 = hashlib.sha256(c0).hexdigest()
    init1 = uploader.init_upload(
        filename="f1.pdf",
        total_chunks=2,
        expected_sha256="0" * 64,
        max_bytes=80,
        case_id="CASE-QUOTA-1",
    )
    uploader.upload_chunk(upload_id=init1["upload_id"], index=0, data=c0, chunk_sha256=sha0)

    # Exceeds per-file max_bytes (60 + 30 > 80)
    oversized = b"b" * 30
    with pytest.raises(QuotaExceededError):
        uploader.upload_chunk(
            upload_id=init1["upload_id"],
            index=1,
            data=oversized,
            chunk_sha256=hashlib.sha256(oversized).hexdigest(),
        )

    # Second upload in same case exceeds case quota (60 + 70 > 120)
    init2 = uploader.init_upload(
        filename="f2.pdf",
        total_chunks=1,
        expected_sha256="0" * 64,
        max_bytes=100,
        case_id="CASE-QUOTA-1",
    )
    big_chunk = b"c" * 70
    with pytest.raises(QuotaExceededError):
        uploader.upload_chunk(
            upload_id=init2["upload_id"],
            index=0,
            data=big_chunk,
            chunk_sha256=hashlib.sha256(big_chunk).hexdigest(),
        )


def test_idempotent_resume_and_immutable_committed_chunks(tmp_path):
    uploader = ChunkedEvidenceUploader(staging_dir=tmp_path)
    c0 = b"%PDF-1.7\n"
    c1 = b"%%EOF\n"
    full_sha = hashlib.sha256(c0 + c1).hexdigest()
    init = uploader.init_upload(filename="resume.pdf", total_chunks=2, expected_sha256=full_sha)
    uid = init["upload_id"]

    r0 = uploader.upload_chunk(
        upload_id=uid, index=0, data=c0, chunk_sha256=hashlib.sha256(c0).hexdigest()
    )
    assert r0["idempotent_replay"] is False

    # Re-sending identical chunk 0 succeeds idempotently
    r0_dup = uploader.upload_chunk(
        upload_id=uid, index=0, data=c0, chunk_sha256=hashlib.sha256(c0).hexdigest()
    )
    assert r0_dup["idempotent_replay"] is True

    # Attempting to overwrite committed chunk 0 with modified data fails
    tampered = b"%PDF-9.9\n"
    with pytest.raises(ChecksumMismatchError):
        uploader.upload_chunk(
            upload_id=uid,
            index=0,
            data=tampered,
            chunk_sha256=hashlib.sha256(tampered).hexdigest(),
        )

    status = uploader.get_resume_status(uid)
    assert status["uploaded_chunks"] == [0]
    assert status["missing_chunks"] == [1]
    assert status["next_chunk_index"] == 1

    uploader.upload_chunk(
        upload_id=uid, index=1, data=c1, chunk_sha256=hashlib.sha256(c1).hexdigest()
    )
    fin = uploader.finalize(uid, commit_to_vault=False)
    assert fin["finalized"] is True
    assert fin["sha256"] == full_sha


def test_api_returns_413_on_quota_exceeded_and_resume_status(tmp_path, monkeypatch):
    test_uploader = ChunkedEvidenceUploader(
        default_max_bytes=50,
        default_case_max_bytes=50,
        staging_dir=tmp_path,
    )
    monkeypatch.setattr(chunked_evidence, "chunked_uploader", test_uploader)

    test_app = FastAPI()
    test_app.include_router(chunked_evidence.router)
    client = TestClient(test_app)

    over_init = client.post(
        "/api/evidence/uploads/init",
        json={"filename": "big.pdf", "total_chunks": 1, "expected_sha256": "0" * 64, "max_bytes": 100},
    )
    assert over_init.status_code == 413

    init = client.post(
        "/api/evidence/uploads/init",
        json={"filename": "small.pdf", "total_chunks": 2, "expected_sha256": "0" * 64, "max_bytes": 40},
    )
    assert init.status_code == 200
    uid = init.json()["upload_id"]

    big_body = b"x" * 45
    over_chunk = client.put(
        f"/api/evidence/uploads/{uid}/chunk/0",
        content=big_body,
        headers={"X-Chunk-Sha256": hashlib.sha256(big_body).hexdigest()},
    )
    assert over_chunk.status_code == 413

    status = client.get(f"/api/evidence/uploads/{uid}/status")
    assert status.status_code == 200
    assert status.json()["missing_chunks"] == [0, 1]
    assert status.json()["max_bytes"] == 40
