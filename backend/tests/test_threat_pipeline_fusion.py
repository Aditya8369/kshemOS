"""Tests for multi-modal threat fusion, sub-quadratic entity resolution, OCC graph ingestion, and safeguard gating."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import threat_pipeline
from app.services.entity_resolution import IncrementalEntityRegistry, resolve_entities
from app.services.graph_occ_store import graph_occ_store
from app.services.privacy_threat_bloom import k_anon_index, regional_bloom

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_pipeline():
    threat_pipeline.reset_pipeline_state()
    yield
    threat_pipeline.reset_pipeline_state()


def test_noisy_or_risk_fusion_bounds_and_monotonicity():
    low = threat_pipeline.fuse_modal_risk({"transcript": 0.2})
    mid = threat_pipeline.fuse_modal_risk({"transcript": 0.6, "upi_risk": 0.55})
    high = threat_pipeline.fuse_modal_risk(
        {"transcript": 0.85, "upi_risk": 0.7, "velocity_smurf": 0.9, "audio_deepfake": 0.8}
    )

    assert 0.0 <= low["fused_probability"] <= mid["fused_probability"] <= high["fused_probability"] <= 1.0
    assert high["risk_band"] == "critical"
    assert high["corroborating_modalities"] == 4


def test_multi_key_blocking_entity_resolution_scales_subquadratically():
    records = [
        {
            "report_id": f"R-{i}",
            "phone": f"98765{(i % 200):05d}" if i < 600 else f"91111{i:05d}",
            "name": f"Target Name {i % 300}",
        }
        for i in range(2000)
    ]
    res = resolve_entities(records)
    assert res["brute_force_pairs"] == (2000 * 1999) // 2
    assert res["comparisons_evaluated"] < 50_000
    assert res["cluster_count"] < 2000


def test_concurrent_occ_pipeline_ingestion_retries_and_preserves_all_edges():
    def run_worker(idx: int):
        return threat_pipeline.correlate_threat(
            {
                "incident_id": f"INC-RACE-{idx}",
                "jurisdiction": "West Zone" if idx % 2 == 0 else "Central Zone",
                "transcript": f"CBI digital arrest demand! Pay Rs 50,000 via scammer{idx}@okicici immediately.",
                "suspect_phone": f"98765001{idx:02d}",
                "beneficiary_account": f"ACC-MULE-{idx:03d}",
                "beneficiary_ifsc": "SBIN0001234",
                "utr_number": f"UTR99887766{idx:02d}",
                "audio_deepfake_score": 0.88,
            }
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(run_worker, range(12)))

    assert all(r["graph_ingestion"]["edges_ingested"] == 3 for r in results)
    snap = graph_occ_store.get_snapshot()
    assert len(snap.edges) == 36
    assert snap.version == 36


def test_end_to_end_correlate_bloom_and_human_gated_proposal_approval():
    from app.security import Principal, get_current_principal

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="officer", subject="OFF-338", officer_id="OFF-338"
    )
    resp = client.post(
        "/api/pipeline/correlate",
        json={
            "incident_id": "INC-E2E-338",
            "jurisdiction": "Central Zone",
            "transcript": (
                "Mumbai Customs CBI narcotics seizure! You are under digital arrest on video call. "
                "Transfer to fraud.mule@ybl (IFSC: HDFC0001020) via https://fake-rbi-verify.xyz"
            ),
            "suspect_name": "Inspector Sharma",
            "suspect_phone": "+91 98111-22334",
            "beneficiary_account": "ACC-9901",
            "beneficiary_ifsc": "HDFC0001020",
            "utr_number": "UTR3380009911",
            "audio_deepfake_score": 0.91,
            "domain_intel_score": 0.85,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["fusion"]["risk_band"] in {"high", "critical"}
    assert "fake-rbi-verify.xyz" in body["iocs"]["domains"]
    assert "fraud.mule@ybl" in body["iocs"]["vpas"]

    # Bloom indicator published in hashed form (raw phone/VPA absent from prefix dump)
    assert len(body["bloom_indicators_published"]) >= 3
    hashed_vpa = threat_pipeline._hash_indicator_for_mesh("vpa", "fraud.mule@ybl")
    assert regional_bloom.might_contain(hashed_vpa) is True
    import hashlib
    expected_prefix = hashlib.sha256(f"{k_anon_index.salt}:{hashed_vpa}".encode("utf-8")).hexdigest()[:5]
    assert len(k_anon_index.query_prefix(expected_prefix)) >= 1

    # Human approval guardrail: proposal starts pending before outbox dispatch
    prop = body["staged_proposal"]
    assert prop is not None
    assert prop["requires_human_approval"] is True
    assert prop["status"] == "PENDING_HUMAN_APPROVAL"

    app.dependency_overrides[get_current_principal] = lambda: Principal(
        role="supervisor", subject="SUP-338", officer_id="SUP-338"
    )
    try:
        approved = client.post(
            f"/api/pipeline/proposals/{prop['proposal_id']}/approve",
            json={"notes": "Verified call recording and bank UTR"},
        )
    finally:
        app.dependency_overrides.clear()
    assert approved.json()["approved_by"] == "SUP-338"
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED_AND_STAGED"
    assert approved.json()["outbox_receipt"]["status"] in {"SUBMITTED", "DISPATCHED", "QUEUED", "DUPLICATE"}

    # Cluster lookup works cleanly
    cid = body["entity_cluster"]["cluster_id"]
    clu_res = client.get(f"/api/pipeline/clusters/{cid}")
    assert clu_res.status_code == 200
    assert clu_res.json()["member_count"] == 1
