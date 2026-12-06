"""Focused tests for PR 1: server-side evidence SHA-256 calculation and expected-digest validation."""

from __future__ import annotations

import hashlib
import tracemalloc

import pytest

from app.services import evidence as evidence_service
from app.services import evidence_upload_link as link_service


@pytest.fixture(autouse=True)
def clean_vault_state():
    evidence_service.reset()
    link_service.reset()
    yield
    evidence_service.reset()
    link_service.reset()


def _base_payload(**overrides) -> dict:
    payload = {
        "case_id": "CASE-HASH-2026-01",
        "incident_id": "INC-EVIDENCE-DELHI-01",
        "title": "Hash Integrity Test Exhibit",
        "file_name": "exhibit.txt",
        "category": "digital_arrest",
    }
    payload.update(overrides)
    return payload


def test_normal_utf8_text_ingestion_computes_server_sha256():
    text = "CBI Digital Arrest Threat — ₹4,50,000 तुरंत ट्रांसफर करें"
    expected = hashlib.sha256(text.encode("utf-8")).hexdigest()

    item = evidence_service.ingest_evidence(_base_payload(raw_content=text))

    assert item["sha256_hash"] == expected
    assert item["file_size_bytes"] == len(text.encode("utf-8"))
    assert item["rfc3161_token"]["digest_value"] == expected

    verification = evidence_service.verify_evidence_integrity(item["id"])
    assert verification["verified"] is True
    assert verification["sha256_match"] is True
    assert verification["calculated_sha256"] == expected


def test_binary_content_ingestion_and_verification():
    raw_bytes = bytes(range(256)) + b"\x80\xff\x00\xfe\xde\xad\xbe\xef"
    expected = hashlib.sha256(raw_bytes).hexdigest()

    item = evidence_service.ingest_evidence(
        _base_payload(
            file_name="capture.bin",
            raw_content=raw_bytes,
            sha256_hash=expected,
        )
    )

    assert item["sha256_hash"] == expected
    assert item["file_size_bytes"] == len(raw_bytes)
    assert evidence_service._raw_payloads[item["id"]] == raw_bytes

    verification = evidence_service.verify_evidence_integrity(item["id"])
    assert verification["verified"] is True
    assert verification["sha256_match"] is True
    assert verification["calculated_sha256"] == expected


def test_bytearray_is_stored_immutably_and_hashed_correctly():
    mutable_buf = bytearray(b"\x01\x02\x03binary-evidence")
    expected = hashlib.sha256(mutable_buf).hexdigest()

    item = evidence_service.ingest_evidence(_base_payload(raw_content=mutable_buf))
    mutable_buf[0] = 0xFF  # Caller mutating original bytearray must not alter vaulted bytes

    assert item["sha256_hash"] == expected
    verification = evidence_service.verify_evidence_integrity(item["id"])
    assert verification["verified"] is True
    assert verification["calculated_sha256"] == expected


def test_empty_content_string_and_bytes_preserve_empty_sha256():
    empty_sha = hashlib.sha256(b"").hexdigest()

    item_str = evidence_service.ingest_evidence(_base_payload(raw_content=""))
    assert item_str["sha256_hash"] == empty_sha
    assert item_str["file_size_bytes"] == 0
    assert evidence_service.verify_evidence_integrity(item_str["id"])["verified"] is True

    item_bytes = evidence_service.ingest_evidence(_base_payload(raw_content=b""))
    assert item_bytes["sha256_hash"] == empty_sha
    assert item_bytes["file_size_bytes"] == 0
    assert evidence_service.verify_evidence_integrity(item_bytes["id"])["verified"] is True


def test_missing_content_preserves_legacy_fallback_distinct_from_empty():
    empty_sha = hashlib.sha256(b"").hexdigest()
    item = evidence_service.ingest_evidence(_base_payload())

    assert item["sha256_hash"] != empty_sha
    assert evidence_service._raw_payloads[item["id"]].startswith("EVIDENCE-RAW-STREAM-")
    assert evidence_service.verify_evidence_integrity(item["id"])["verified"] is True


def test_large_content_hashing_matches_and_avoids_full_size_copy():
    # 5 MiB string and 5 MiB binary payload
    large_text = ("A" * 1024 + "₹") * 5120  # > 5 MiB in UTF-8
    expected_text_sha = hashlib.sha256(large_text.encode("utf-8")).hexdigest()

    tracemalloc.start()
    try:
        before_cur, _ = tracemalloc.get_traced_memory()
        tracemalloc.reset_peak()
        calculated = evidence_service.compute_sha256(large_text)
        _, peak_after = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert calculated == expected_text_sha
    # Chunked UTF-8 hashing should not allocate an extra ~5+ MiB full-size encoded bytes copy
    assert (peak_after - before_cur) < 1024 * 1024

    item_text = evidence_service.ingest_evidence(_base_payload(raw_content=large_text))
    assert item_text["sha256_hash"] == expected_text_sha
    assert evidence_service._raw_payloads[item_text["id"]] is large_text

    large_bytes = b"\xab\xcd\xef\x01" * (1024 * 1024 + 256)  # ~4 MiB
    expected_bytes_sha = hashlib.sha256(large_bytes).hexdigest()
    item_bytes = evidence_service.ingest_evidence(_base_payload(raw_content=large_bytes))
    assert item_bytes["sha256_hash"] == expected_bytes_sha
    assert evidence_service._raw_payloads[item_bytes["id"]] is large_bytes


def test_correct_expected_digest_accepted_and_stored_lowercase():
    content = "Verified forensic call log"
    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()

    item_lower = evidence_service.ingest_evidence(
        _base_payload(raw_content=content, sha256_hash=expected)
    )
    assert item_lower["sha256_hash"] == expected

    item_upper = evidence_service.ingest_evidence(
        _base_payload(raw_content=content, sha256_hash=expected.upper())
    )
    assert item_upper["sha256_hash"] == expected


def test_missing_expected_digest_none_is_calculated_normally():
    content = "Payload without expected digest"
    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()

    item = evidence_service.ingest_evidence(
        _base_payload(raw_content=content, sha256_hash=None)
    )
    assert item["sha256_hash"] == expected


def test_incorrect_expected_digest_is_rejected_without_side_effects():
    content = "Authentic payload"
    wrong_digest = "0" * 64
    before_ids = set(evidence_service._evidence_store.keys())

    with pytest.raises(evidence_service.EvidenceHashValidationError, match="mismatch"):
        evidence_service.ingest_evidence(
            _base_payload(raw_content=content, sha256_hash=wrong_digest)
        )

    assert set(evidence_service._evidence_store.keys()) == before_ids
    assert set(evidence_service._raw_payloads.keys()) == before_ids
    assert set(evidence_service._custodial_ledgers.keys()) == before_ids


@pytest.mark.parametrize(
    "bad_digest",
    [
        "",
        "   ",
        "abc123",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        f" { 'a' * 64 }",
        f"{'a' * 64}\n",
        12345,
    ],
)
def test_malformed_expected_digest_is_rejected(bad_digest):
    before_ids = set(evidence_service._evidence_store.keys())

    with pytest.raises(evidence_service.EvidenceHashValidationError, match="Invalid sha256_hash"):
        evidence_service.ingest_evidence(
            _base_payload(raw_content="some content", sha256_hash=bad_digest)
        )

    assert set(evidence_service._evidence_store.keys()) == before_ids


def test_sha256_fingerprint_cannot_override_calculated_digest():
    content = "Fingerprint check"
    wrong_digest = "f" * 64

    with pytest.raises(evidence_service.EvidenceHashValidationError, match="sha256_fingerprint"):
        evidence_service.ingest_evidence(
            _base_payload(raw_content=content, sha256_fingerprint=wrong_digest)
        )


def test_raw_payload_content_is_hashed_when_raw_content_omitted():
    payload = "Evidence submitted via raw_payload_content"
    expected = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    item = evidence_service.ingest_evidence(_base_payload(raw_payload_content=payload))
    assert item["sha256_hash"] == expected
    assert evidence_service.verify_evidence_integrity(item["id"])["verified"] is True


def test_upload_link_ingestion_verifies_expected_digest():
    link = link_service.create_upload_link(
        {
            "report_id": "RPT-HASH-01",
            "incident_id": "INC-EVIDENCE-DELHI-01",
            "title": "Citizen Upload Hash Check",
            "allowed_file_types": ["text/plain"],
        }
    )
    payload_text = "Citizen screenshot text payload"
    expected = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        link_service.upload_evidence_via_link(
            link["token"],
            {
                "file_name": "proof.txt",
                "mime_type": "text/plain",
                "raw_payload_content": payload_text,
                "sha256_hash": "1" * 64,
            },
        )

    # Link remains active after failed hash check, and succeeds with matching uppercase digest
    result = link_service.upload_evidence_via_link(
        link["token"],
        {
            "file_name": "proof.txt",
            "mime_type": "text/plain",
            "raw_payload_content": payload_text,
            "sha256_hash": expected.upper(),
        },
    )
    assert result["success"] is True
    assert result["receipt"]["sha256_fingerprint"] == expected


def test_router_ingest_rejects_mismatched_and_malformed_hashes():
    from fastapi import HTTPException
    from app.models import EvidenceIngestRequest
    from app.routers import evidence as evidence_router
    from app.security import Principal
    from app.services import incidents

    incidents.reset()
    incidents.seed_sample_evidence_incidents()
    principal = Principal(
        role="supervisor",
        subject="OFF-SUP-DELHI",
        officer_id="OFF-SUP-DELHI",
        jurisdiction_id="JUR-DELHI-METRO",
        regions=("Central Zone",),
    )

    content = "Router level hash validation check"
    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()

    # Mismatched sha256_hash -> 422
    with pytest.raises(HTTPException) as exc_mismatch:
        evidence_router.ingest_evidence(
            EvidenceIngestRequest(
                incident_id="INC-EVIDENCE-DELHI-01",
                title="Mismatch",
                file_name="m.txt",
                raw_content=content,
                sha256_hash="0" * 64,
            ),
            principal=principal,
        )
    assert exc_mismatch.value.status_code == 422

    # Mismatched sha256_fingerprint -> 422 (must NOT be stripped by request schema)
    with pytest.raises(HTTPException) as exc_fp_mismatch:
        evidence_router.ingest_evidence(
            EvidenceIngestRequest(
                incident_id="INC-EVIDENCE-DELHI-01",
                title="Fingerprint mismatch",
                file_name="m.txt",
                raw_content=content,
                sha256_fingerprint="f" * 64,
            ),
            principal=principal,
        )
    assert exc_fp_mismatch.value.status_code == 422

    # Malformed sha256_fingerprint -> 422
    with pytest.raises(HTTPException) as exc_fp_malformed:
        evidence_router.ingest_evidence(
            EvidenceIngestRequest(
                incident_id="INC-EVIDENCE-DELHI-01",
                title="Fingerprint malformed",
                file_name="m.txt",
                raw_content=content,
                sha256_fingerprint="not-a-valid-sha256",
            ),
            principal=principal,
        )
    assert exc_fp_malformed.value.status_code == 422

    # Malformed empty digest -> 422
    with pytest.raises(HTTPException) as exc_empty:
        evidence_router.ingest_evidence(
            EvidenceIngestRequest(
                incident_id="INC-EVIDENCE-DELHI-01",
                title="Empty hash",
                file_name="m.txt",
                raw_content=content,
                sha256_hash="",
            ),
            principal=principal,
        )
    assert exc_empty.value.status_code == 422

    # Conflicting dual content via HTTP request -> 422
    with pytest.raises(HTTPException) as exc_conflict_content:
        evidence_router.ingest_evidence(
            EvidenceIngestRequest(
                incident_id="INC-EVIDENCE-DELHI-01",
                title="Conflicting content",
                file_name="c.txt",
                raw_content="payload A",
                raw_payload_content="payload B",
            ),
            principal=principal,
        )
    assert exc_conflict_content.value.status_code == 422

    # Matching uppercase digest -> 201 / stored lowercase server hash
    created = evidence_router.ingest_evidence(
        EvidenceIngestRequest(
            incident_id="INC-EVIDENCE-DELHI-01",
            title="Valid uppercase hash",
            file_name="v.txt",
            raw_content=content,
            sha256_hash=expected.upper(),
            sha256_fingerprint=expected,
        ),
        principal=principal,
    )
    assert created["sha256_hash"] == expected


def _snapshot_vault_state():
    return (
        dict(evidence_service._raw_payloads),
        set(evidence_service._evidence_store.keys()),
        {k: len(v) for k, v in evidence_service._custodial_ledgers.items()},
    )


def test_rejected_expected_digest_without_content_causes_zero_mutations():
    baseline = evidence_service.ingest_evidence(_base_payload(raw_content="baseline-01"))
    base_e_num = int(baseline["id"].rsplit("-", 1)[1])
    base_log_num = int(evidence_service.get_custodial_ledger(baseline["id"])[0]["log_id"].split("-")[1])
    before = _snapshot_vault_state()

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        evidence_service.ingest_evidence(_base_payload(sha256_hash="a" * 64))

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        evidence_service.ingest_evidence(_base_payload(sha256_fingerprint="b" * 64))

    assert _snapshot_vault_state() == before

    # Next valid ingest receives immediately consecutive counter values (zero skipped IDs)
    valid = evidence_service.ingest_evidence(_base_payload(raw_content="clean start"))
    assert int(valid["id"].rsplit("-", 1)[1]) == base_e_num + 1
    assert int(evidence_service.get_custodial_ledger(valid["id"])[0]["log_id"].split("-")[1]) == base_log_num + 1


def test_missing_title_leaves_no_orphan_payload_and_counters_unchanged():
    baseline = evidence_service.ingest_evidence(_base_payload(raw_content="baseline-02"))
    base_e_num = int(baseline["id"].rsplit("-", 1)[1])
    base_log_num = int(evidence_service.get_custodial_ledger(baseline["id"])[0]["log_id"].split("-")[1])
    before = _snapshot_vault_state()

    payload_without_title = {
        "case_id": "CASE-HASH-2026-01",
        "file_name": "orphan.txt",
        "raw_content": "should never enter _raw_payloads",
    }
    with pytest.raises(ValueError):
        evidence_service.ingest_evidence(payload_without_title)

    with pytest.raises(ValueError):
        evidence_service.ingest_evidence(_base_payload(title=None, raw_content="none title"))

    assert _snapshot_vault_state() == before

    valid = evidence_service.ingest_evidence(_base_payload(raw_content="valid follow-up"))
    assert int(valid["id"].rsplit("-", 1)[1]) == base_e_num + 1
    assert int(evidence_service.get_custodial_ledger(valid["id"])[0]["log_id"].split("-")[1]) == base_log_num + 1


def test_conflicting_and_matching_dual_content_fields():
    baseline = evidence_service.ingest_evidence(_base_payload(raw_content="baseline-03"))
    base_e_num = int(baseline["id"].rsplit("-", 1)[1])
    before = _snapshot_vault_state()

    # Different strings rejected cleanly
    with pytest.raises(ValueError):
        evidence_service.ingest_evidence(
            _base_payload(raw_content="alpha", raw_payload_content="beta")
        )

    # Different types (bytes vs str) must NOT be silently coerced
    with pytest.raises(ValueError):
        evidence_service.ingest_evidence(
            _base_payload(raw_content=b"abc", raw_payload_content="abc")
        )

    assert _snapshot_vault_state() == before

    # Identical string values succeed and still consume consecutive counter slot
    text = "identical dual payload"
    item_text = evidence_service.ingest_evidence(
        _base_payload(raw_content=text, raw_payload_content=text)
    )
    assert int(item_text["id"].rsplit("-", 1)[1]) == base_e_num + 1
    assert item_text["sha256_hash"] == hashlib.sha256(text.encode("utf-8")).hexdigest()

    # Identical empty string values succeed
    item_empty = evidence_service.ingest_evidence(
        _base_payload(raw_content="", raw_payload_content="")
    )
    assert item_empty["sha256_hash"] == hashlib.sha256(b"").hexdigest()
    assert item_empty["file_size_bytes"] == 0

    # Identical binary values (bytes vs memoryview) succeed
    raw_bytes = b"\x00\x01\xfe\xffidentical-bytes"
    item_bytes = evidence_service.ingest_evidence(
        _base_payload(raw_content=raw_bytes, raw_payload_content=memoryview(raw_bytes))
    )
    assert item_bytes["sha256_hash"] == hashlib.sha256(raw_bytes).hexdigest()


def test_memoryview_payload_is_normalized_and_verified():
    raw_bytes = b"\x89PNG\r\n\x1a\nmemoryview-payload"
    expected = hashlib.sha256(raw_bytes).hexdigest()

    item = evidence_service.ingest_evidence(
        _base_payload(raw_content=memoryview(raw_bytes), sha256_hash=expected)
    )
    assert item["sha256_hash"] == expected
    assert item["file_size_bytes"] == len(raw_bytes)
    assert type(evidence_service._raw_payloads[item["id"]]) is bytes
    assert evidence_service._raw_payloads[item["id"]] == raw_bytes
    assert evidence_service.verify_evidence_integrity(item["id"])["verified"] is True


def test_dual_expected_digest_fields_must_agree():
    before = _snapshot_vault_state()
    content = "dual expected digest check"
    expected = hashlib.sha256(content.encode("utf-8")).hexdigest()

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        evidence_service.ingest_evidence(
            _base_payload(
                raw_content=content,
                sha256_hash=expected,
                sha256_fingerprint="0" * 64,
            )
        )

    assert _snapshot_vault_state() == before

    item = evidence_service.ingest_evidence(
        _base_payload(
            raw_content=content,
            sha256_hash=expected,
            sha256_fingerprint=expected.upper(),
        )
    )
    assert item["sha256_hash"] == expected


def test_upload_link_forwarding_and_validation_of_sha256_fingerprint():
    link = link_service.create_upload_link(
        {
            "report_id": "RPT-FP-01",
            "incident_id": "INC-EVIDENCE-DELHI-01",
            "title": "Citizen Upload Fingerprint Check",
            "allowed_file_types": ["text/plain"],
        }
    )
    payload_text = "Citizen upload fingerprint payload"
    expected = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()

    with pytest.raises(evidence_service.EvidenceHashValidationError):
        link_service.upload_evidence_via_link(
            link["token"],
            {
                "file_name": "proof.txt",
                "mime_type": "text/plain",
                "raw_payload_content": payload_text,
                "sha256_fingerprint": "e" * 64,
            },
        )

    result = link_service.upload_evidence_via_link(
        link["token"],
        {
            "file_name": "proof.txt",
            "mime_type": "text/plain",
            "raw_payload_content": payload_text,
            "sha256_fingerprint": expected.upper(),
        },
    )
    assert result["success"] is True
    assert result["receipt"]["sha256_fingerprint"] == expected


def test_upload_link_request_model_preserves_sha256_fingerprint():
    from app.models import UploadEvidenceViaLinkRequest

    req = UploadEvidenceViaLinkRequest(
        token="TOK-CHECK-1",
        file_name="proof.txt",
        mime_type="text/plain",
        raw_payload_content="Citizen upload fingerprint payload",
        sha256_fingerprint="e" * 64,
    )
    assert req.model_dump()["sha256_fingerprint"] == "e" * 64


def test_internal_callers_propagate_hash_errors_and_handle_non_hash_failures(monkeypatch):
    from app.models import (
        StageUniformInspectionRequest,
        TakedownNoticeRequest,
        VideoForensicAnalysisRequest,
        VoiceDeepfakeInspectionRequest,
    )
    from app.services import (
        stage_uniform_inspector,
        takedown_service,
        video_forensics,
        voice_deepfake_detector,
    )

    sample_stage_req = StageUniformInspectionRequest(
        image_data="ZmFrZS1pbWFnZS1ieXRlcw==",
        file_name="call_capture.png",
        claimed_agency="CBI",
        save_to_evidence_vault=True,
    )
    sample_video_req = VideoForensicAnalysisRequest(
        video_data="ZmFrZS12aWRlby1ieXRlcw==",
        claimed_agency="CBI",
        save_to_evidence_vault=True,
    )
    sample_voice_req = VoiceDeepfakeInspectionRequest(
        audio_data="ZmFrZS1hdWRpby1ieXRlcw==",
        file_name="deepfake_cbi.wav",
        save_to_evidence_vault=True,
    )
    sample_takedown_req = TakedownNoticeRequest(
        target_url="https://sbi-kyc-alert.top/login.php",
        brand_impersonated="SBI",
        save_to_evidence_vault=True,
    )

    def _raise_hash_error(*args, **kwargs):
        raise evidence_service.EvidenceHashValidationError("simulated hash validation error")

    def _raise_runtime_error(*args, **kwargs):
        raise RuntimeError("simulated transient vault outage")

    # 1. Hash validation errors must propagate from every internal caller
    monkeypatch.setattr(stage_uniform_inspector, "ingest_evidence", _raise_hash_error)
    with pytest.raises(evidence_service.EvidenceHashValidationError):
        stage_uniform_inspector.default_stage_inspector_service.inspect_stage(sample_stage_req)

    monkeypatch.setattr(video_forensics, "ingest_evidence", _raise_hash_error)
    with pytest.raises(evidence_service.EvidenceHashValidationError):
        video_forensics.default_video_forensics_service.analyze_video_call(sample_video_req)

    monkeypatch.setattr(evidence_service, "ingest_evidence", _raise_hash_error)
    with pytest.raises(evidence_service.EvidenceHashValidationError):
        voice_deepfake_detector.analyze_voice_recording(sample_voice_req)
    with pytest.raises(evidence_service.EvidenceHashValidationError):
        takedown_service.generate_takedown_notice(sample_takedown_req)

    # 2. Non-hash vault exceptions degrade to vaulted_evidence_id=None without fake IDs
    monkeypatch.setattr(stage_uniform_inspector, "ingest_evidence", _raise_runtime_error)
    stage_res = stage_uniform_inspector.default_stage_inspector_service.inspect_stage(sample_stage_req)
    assert stage_res.vaulted_evidence_id is None

    monkeypatch.setattr(video_forensics, "ingest_evidence", _raise_runtime_error)
    video_res = video_forensics.default_video_forensics_service.analyze_video_call(sample_video_req)
    assert video_res.vaulted_evidence_id is None

    monkeypatch.setattr(evidence_service, "ingest_evidence", _raise_runtime_error)
    voice_res = voice_deepfake_detector.analyze_voice_recording(sample_voice_req)
    assert voice_res.vaulted_evidence_id is None
    takedown_res = takedown_service.generate_takedown_notice(sample_takedown_req)
    assert takedown_res.vaulted_evidence_id is None
