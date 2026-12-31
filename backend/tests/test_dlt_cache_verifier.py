"""Unit tests for DLT SMS header TTL cache & lookalike spoof detector (#1105)."""

from __future__ import annotations

from app.services.dlt_cache_verifier import DltSenderCache


def test_ttl_cache_hits_misses_expiry_and_spoof_detection():
    cache = DltSenderCache(ttl_seconds=60.0, max_entries=10)
    t0 = 1000.0

    r1 = cache.verify("VK-SBIINB", now_ts=t0)
    assert r1["status"] == "verified"
    assert r1["cache_hit"] is False

    r2 = cache.verify("AD-SBIINB", now_ts=t0 + 10)
    assert r2["cache_hit"] is True

    # Expired after TTL
    r3 = cache.verify("VK-SBIINB", now_ts=t0 + 61)
    assert r3["cache_hit"] is False

    # Lookalike homoglyph / edit-distance-1 spoof
    spoof = cache.verify("VM-SB1INB", now_ts=t0)
    assert spoof["status"] == "suspected_spoof"
    assert spoof["spoof_of"] == "SBIINB"
    assert spoof["risk_band"] == "high"

    st = cache.stats()
    assert st["hits"] == 1
    assert st["misses"] == 3
