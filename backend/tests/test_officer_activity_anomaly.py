from app.services.officer_activity_anomaly import (
    OfficerActivityAnomalyDetector,
)


def make_event(index, actor="OFF-101", resource=None):
    return {
        "event_id": f"EV-{index}",
        "actor_id": actor,
        "actor_role": "officer",
        "action": "INCIDENT_VIEW",
        "resource_type": "incident",
        "resource_id": resource or f"INC-{index}",
        "occurred_at": 1000 + index,
    }


def test_normal_activity_creates_no_alert():
    detector = OfficerActivityAnomalyDetector(max_accesses=5)
    events = [make_event(i) for i in range(3)]

    assert detector.analyze(events) == []


def test_excessive_access_creates_explainable_alert():
    detector = OfficerActivityAnomalyDetector(max_accesses=3)
    events = [make_event(i) for i in range(5)]

    alerts = detector.analyze(events)

    assert len(alerts) == 1
    assert alerts[0]["anomaly_type"] == "excessive_access_frequency"
    assert alerts[0]["actor_id"] == "OFF-101"
    assert len(alerts[0]["event_ids"]) == 5
    assert alerts[0]["explanation"]


def test_abnormal_resource_access_is_detected():
    detector = OfficerActivityAnomalyDetector(
        max_accesses=20,
        max_unique_resources=2,
    )
    events = [make_event(i) for i in range(4)]

    alerts = detector.analyze(events)

    assert len(alerts) == 1
    assert alerts[0]["anomaly_type"] == "abnormal_resource_access"


def test_ignored_officer_is_not_flagged():
    detector = OfficerActivityAnomalyDetector(
        max_accesses=2,
        ignored_actors={"OFF-101"},
    )
    events = [make_event(i) for i in range(5)]

    assert detector.analyze(events) == []


def test_ignored_action_is_not_counted():
    detector = OfficerActivityAnomalyDetector(
        max_accesses=2,
        ignored_actions={"INCIDENT_VIEW"},
    )
    events = [make_event(i) for i in range(5)]

    assert detector.analyze(events) == []


def test_non_officer_events_are_ignored():
    detector = OfficerActivityAnomalyDetector(max_accesses=2)
    events = [make_event(i) for i in range(5)]

    for event in events:
        event["actor_role"] = "admin"

    assert detector.analyze(events) == []
