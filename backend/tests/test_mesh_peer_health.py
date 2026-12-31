"""Unit tests for regional threat mesh peer health & quarantine circuit breaker (#1115)."""

from __future__ import annotations

from app.services.mesh_peer_health import MeshPeerHealthMonitor


def test_peer_quarantine_recovery_and_staleness():
    mon = MeshPeerHealthMonitor(failure_threshold=3, recovery_heartbeats=2, stale_after_seconds=60)
    t0 = 1000.0
    assert mon.record_heartbeat("peer-west", healthy=False, now_ts=t0)["status"] == "healthy"
    assert mon.record_heartbeat("peer-west", healthy=False, now_ts=t0 + 1)["status"] == "healthy"
    q = mon.record_heartbeat("peer-west", healthy=False, now_ts=t0 + 2)
    assert q["status"] == "quarantined"
    assert q["eligible_for_sync"] is False

    # Single healthy heartbeat must not flap out of quarantine
    assert mon.record_heartbeat("peer-west", healthy=True, now_ts=t0 + 3)["status"] == "quarantined"
    # Second consecutive healthy heartbeat restores peer
    assert mon.record_heartbeat("peer-west", healthy=True, now_ts=t0 + 4)["status"] == "healthy"

    # Staleness quarantines peer automatically
    stale_view = mon.list_peers(now_ts=t0 + 200)[0]
    assert stale_view["stale"] is True
    assert stale_view["eligible_for_sync"] is False


def test_manual_release_restores_peer():
    mon = MeshPeerHealthMonitor(failure_threshold=2, recovery_heartbeats=2)
    mon.record_heartbeat("node-a", healthy=False, reason="malformed")
    mon.record_heartbeat("node-a", healthy=False, reason="malformed")
    assert mon.list_peers()[0]["eligible_for_sync"] is False
    released = mon.release_peer("node-a")
    assert released["eligible_for_sync"] is True
