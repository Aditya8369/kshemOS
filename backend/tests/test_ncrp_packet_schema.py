"""Unit and API tests for NCRP/I4C complaint packet schema compiler (#1119)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import complaint_packet, ncrp_drafter
from app.services.ncrp_packet_schema import PacketValidationError, compile_validated_ncrp_packet


VALID_PAYLOAD = {
    "complainant_name": "A. Citizen",
    "incident_timestamp": "2026-12-28T10:00:00Z",
    "utr_number": "UTR436123456789",
    "amount_inr": 25000.5,
    "bank_or_vpa": "fraud@okaxis",
    "narrative": "Coerced into sending funds via fake customs parcel call.",
    "evidence_refs": ["EV-2", "EV-1"],
}


def test_compile_validated_packet_is_deterministic_and_escapes_html():
    r1 = compile_validated_ncrp_packet(VALID_PAYLOAD)
    r2 = compile_validated_ncrp_packet(VALID_PAYLOAD)
    assert r1["packet"]["packet_sha256"] == r2["packet"]["packet_sha256"]
    assert r1["packet"]["evidence_refs"] == ["EV-1", "EV-2"]
    assert r1["packet"]["utr_number"] in r1["printable_html"]

    xss_case = compile_validated_ncrp_packet({**VALID_PAYLOAD, "narrative": "<script>alert(1)</script> fraud report"})
    assert "<script>" not in xss_case["printable_html"]


def test_compile_validated_packet_reports_missing_utr_and_amount():
    with pytest.raises(PacketValidationError) as exc_info:
        compile_validated_ncrp_packet({"complainant_name": "A. Citizen", "amount_inr": -1})
    fields = {e["field"] for e in exc_info.value.errors}
    assert {"utr_number", "amount_inr", "bank_or_vpa", "narrative", "incident_timestamp"} <= fields


def test_packet_compile_validated_endpoints():
    test_app = FastAPI()
    test_app.include_router(ncrp_drafter.router)
    test_app.include_router(complaint_packet.router)
    client = TestClient(test_app)

    assert client.post("/api/ncrp-drafter/compile-validated", json=VALID_PAYLOAD).status_code == 200
    assert client.post("/api/packet/compile-validated", json=VALID_PAYLOAD).status_code == 200

    bad = client.post("/api/packet/compile-validated", json={"complainant_name": "X"})
    assert bad.status_code == 422
    assert bad.json()["code"] == "packet_validation_failed"
