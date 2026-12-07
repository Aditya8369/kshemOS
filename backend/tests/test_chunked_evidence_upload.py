"""Tests for resumable chunked evidence uploads, checksums, and magic-byte gate."""

import hashlib

import pytest

from app.services.chunked_evidence_upload import (
    ChecksumMismatchError,
    ChunkedEvidenceUploader,
    MagicByteValidationError,
)


def test_out_of_order_and_resumed_chunk_upload_succeeds():
    uploader = ChunkedEvidenceUploader()
    c0 = b"%PDF-1.7\n"
    c1 = b"%%EOF\n"
    full = c0 + c1
    full_sha = hashlib.sha256(full).hexdigest()

    init = uploader.init_upload(filename="warrant.pdf", total_chunks=2, expected_sha256=full_sha)
    uid = init["upload_id"]

    # Upload chunk 1 first (out of order)
    r1 = uploader.upload_chunk(
        upload_id=uid,
        index=1,
        data=c1,
        chunk_sha256=hashlib.sha256(c1).hexdigest(),
    )
    assert r1["missing_chunks"] == [0]
    assert uploader.missing_chunks(uid) == [0]

    # Resume with chunk 0
    r0 = uploader.upload_chunk(
        upload_id=uid,
        index=0,
        data=c0,
        chunk_sha256=hashlib.sha256(c0).hexdigest(),
    )
    assert r0["missing_chunks"] == []

    fin = uploader.finalize(uid)
    assert fin["finalized"] is True
    assert fin["sha256"] == full_sha


def test_corrupt_chunk_checksum_rejected():
    uploader = ChunkedEvidenceUploader()
    init = uploader.init_upload(filename="doc.pdf", total_chunks=1, expected_sha256="0" * 64)
    with pytest.raises(ChecksumMismatchError):
        uploader.upload_chunk(
            upload_id=init["upload_id"],
            index=0,
            data=b"%PDF-1.4",
            chunk_sha256="f" * 64,
        )


def test_spoofed_executable_blocked_by_magic_byte_gate():
    uploader = ChunkedEvidenceUploader()
    payload = b"MZ\x90\x00\x03\x00\x00\x00"
    sha = hashlib.sha256(payload).hexdigest()
    init = uploader.init_upload(filename="fake_notice.pdf", total_chunks=1, expected_sha256=sha)
    uid = init["upload_id"]
    uploader.upload_chunk(upload_id=uid, index=0, data=payload, chunk_sha256=sha)

    with pytest.raises(MagicByteValidationError, match="Executable or script signature blocked"):
        uploader.finalize(uid)
