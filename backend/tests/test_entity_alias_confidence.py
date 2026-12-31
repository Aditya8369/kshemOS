"""Unit and API tests for cross-case entity alias resolution & confidence scoring (#961)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import entity_correlator, entity_resolution
from app.services.entity_normalizer import correlate_incident_cases
from app.services.entity_resolution import (
    compute_link_confidence,
    normalize_device_id,
    normalize_email,
    resolve_entities,
)


def test_alias_normalization_and_fuzzy_only_is_low_confidence():
    assert normalize_email("A.B.C+tag@gmail.com") == "abc@gmail.com"
    assert normalize_device_id("DEV-99:AA!") == "dev-99aa"

    score_fuzzy, breakdown_fuzzy, tier_fuzzy = compute_link_confidence(["fuzzy_name:0.95"])
    assert score_fuzzy < 0.35
    assert tier_fuzzy == "low_confidence"
    assert breakdown_fuzzy[0]["signal"] == "fuzzy_name"

    score_multi, _, tier_multi = compute_link_confidence(["exact_phone", "exact_vpa", "exact_device"])
    assert 0.80 <= score_multi <= 1.0
    assert tier_multi == "confirmed_identity"


def test_resolve_entities_filters_by_min_confidence_and_explains_links():
    records = [
        {"report_id": "R1", "name": "Rahul Sharma", "phone": "+91 98765-43210", "vpa": "Scam@UPI"},
        {"report_id": "R2", "name": "Rahul Sharma", "phone": "9876543210", "vpa": "scam@upi"},
        {"report_id": "R3", "name": "Rahul Sharm", "phone": ""},  # name-only similarity
    ]

    loose = resolve_entities(records, min_confidence=0.0)
    assert len(loose["provenance_links"]) >= 2

    strict = resolve_entities(records, min_confidence=0.6)
    assert strict["cluster_count"] == 2
    assert len(strict["provenance_links"]) == 1
    link = strict["provenance_links"][0]
    assert {link["source"], link["target"]} == {"R1", "R2"}
    assert link["confidence"] >= 0.6
    assert link["signal_breakdown"]


def test_correlate_incident_cases_weighted_links_and_threshold():
    cases = [
        {"case_id": "C1", "phones": ["+91 98765 43210"], "vpas": ["fraud@okaxis"]},
        {"case_id": "C2", "phones": ["9876543210"], "vpas": ["fraud@okaxis"]},
        {"case_id": "C3", "domains": ["phish-bank.xyz"]},
        {"case_id": "C4", "domains": ["www.phish-bank.xyz"]},
    ]
    res_all = correlate_incident_cases(cases, min_confidence=0.0)
    assert len(res_all["case_links"]) == 2
    assert res_all["case_links"][0]["confidence"] > res_all["case_links"][1]["confidence"]

    res_high = correlate_incident_cases(cases, min_confidence=0.6)
    assert len(res_high["case_links"]) == 1
    assert res_high["linked_thread_count"] == 1


def test_entity_resolution_and_correlator_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(entity_resolution.router)
    test_app.include_router(entity_correlator.router)
    client = TestClient(test_app)

    r1 = client.post(
        "/api/entity-resolution/resolve",
        json={
            "min_confidence": 0.5,
            "records": [
                {"report_id": "A", "phone": "+91 98111-22222", "vpa": "x@upi"},
                {"report_id": "B", "phone": "9811122222", "vpa": "x@upi"},
            ],
        },
    )
    assert r1.status_code == 200
    assert r1.json()["cluster_count"] == 1
    assert r1.json()["provenance_links"][0]["confidence"] >= 0.5

    r2 = client.post(
        "/api/correlator/correlate",
        json={
            "min_confidence": 0.4,
            "cases": [
                {"case_id": "C-1", "phones": ["+91 98111-22222"]},
                {"case_id": "C-2", "phones": ["9811122222"]},
            ],
        },
    )
    assert r2.status_code == 200
    assert len(r2.json()["case_links"]) == 1
    assert r2.json()["case_links"][0]["signals"]
