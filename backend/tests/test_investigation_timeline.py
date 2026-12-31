from app.services.investigation_timeline import (
    normalize_timeline_event,
    sort_timeline_events,
)


def test_normalize_timeline_event_preserves_original_timestamp():
    event = {
        "id": "EV-101",
        "incident_id": "INC-001",
        "event_type": "incident.created",
        "timestamp": 1735689600,
        "description": "Incident created",
        "status": "open",
        "internal_secret": "must-not-be-exposed",
    }

    result = normalize_timeline_event("incident", event, "incident")

    assert result["event_id"] == "EV-101"
    assert result["incident_id"] == "INC-001"
    assert result["timestamp_ms"] == 1735689600000
    assert result["original_timestamp"] == 1735689600
    assert result["metadata"] == {"status": "open"}
    assert "internal_secret" not in result


def test_normalize_timeline_event_supports_iso_timestamps():
    result = normalize_timeline_event(
        "audit",
        {"created_at": "2025-01-01T00:00:00Z"},
        "admin",
    )

    assert result["timestamp_ms"] == 1735689600000


def test_sort_timeline_events_orders_chronologically():
    events = [
        {"event_id": "B", "timestamp_ms": 2000},
        {"event_id": "A", "timestamp_ms": 1000},
        {"event_id": "C", "timestamp_ms": None},
    ]

    result = sort_timeline_events(events)

    assert [event["event_id"] for event in result] == ["A", "B", "C"]


def test_sort_timeline_events_uses_event_id_for_equal_timestamps():
    events = [
        {"event_id": "B", "timestamp_ms": 1000},
        {"event_id": "A", "timestamp_ms": 1000},
    ]

    result = sort_timeline_events(events)

    assert [event["event_id"] for event in result] == ["A", "B"]

def test_sort_timeline_events_reverse_chronologically():
    events = [
        {"event_id": "A", "timestamp_ms": 1000},
        {"event_id": "C", "timestamp_ms": 3000},
        {"event_id": "B", "timestamp_ms": 2000},
        {"event_id": "D", "timestamp_ms": None},
    ]

    result = sort_timeline_events(events, reverse=True)

    assert [event["event_id"] for event in result] == ["C", "B", "A", "D"]
