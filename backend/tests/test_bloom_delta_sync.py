"""Unit and API tests for privacy-preserving Bloom filter delta sync & telemetry (#1006)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import privacy_threat_bloom
from app.services.bloom_delta_sync import DeltaBloomFilter


def test_delta_sync_and_idempotent_replica_application():
    primary = DeltaBloomFilter(bit_size=256, hash_count=3, max_epoch_history=4)
    replica = DeltaBloomFilter(bit_size=256, hash_count=3, max_epoch_history=4)

    e1 = primary.add("fraud@okaxis")
    assert e1 == 1
    d1 = primary.export_delta(since_epoch=0)
    assert d1["mode"] == "delta"
    assert len(d1["bit_indices"]) <= 3
    # Raw indicator must never leak in delta payload
    assert "fraud@okaxis" not in str(d1)

    replica.apply_delta(d1)
    replica.apply_delta(d1)  # idempotent duplicate
    assert replica.might_contain("fraud@okaxis") is True

    # Out-of-window client falls back to full_sync
    for i in range(6):
        primary.add(f"mule-{i}@upi")
    stale = primary.export_delta(since_epoch=0)
    assert stale["mode"] == "full_sync"
    replica.apply_delta(stale)
    assert replica.might_contain("mule-5@upi") is True


def test_false_positive_telemetry_and_saturation_rotation():
    bf = DeltaBloomFilter(bit_size=64, hash_count=3, max_saturation=0.4)
    assert bf.get_telemetry()["saturation_ratio"] == 0.0
    assert bf.rotate_if_saturated() is False

    for i in range(25):
        bf.add(f"indicator-{i}")
    tel = bf.get_telemetry()
    assert tel["saturation_ratio"] >= 0.4
    assert tel["rotation_recommended"] is True
    assert tel["estimated_false_positive_rate"] > 0.0
    assert bf.rotate_if_saturated() is True
    assert bf.get_telemetry()["set_bit_count"] == 0

    with pytest.raises(ValueError):
        DeltaBloomFilter(bit_size=10)


def test_bloom_delta_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(privacy_threat_bloom.router)
    client = TestClient(test_app)

    ins = client.post("/api/privacy-bloom/insert", json={"indicator": "scam-test@upi"})
    assert ins.status_code == 200
    assert ins.json()["epoch"] >= 1

    tel = client.get("/api/privacy-bloom/telemetry")
    assert tel.status_code == 200
    assert "saturation_ratio" in tel.json()

    delta = client.get("/api/privacy-bloom/delta-sync?since_epoch=0")
    assert delta.status_code == 200
    assert delta.json()["mode"] in {"delta", "full_sync"}
