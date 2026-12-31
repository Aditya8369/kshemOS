import pytest

from app.services.reconciliation import (
    DataConsistencyReconciler,
    ReconciliationError,
)


@pytest.fixture
def reconciler():
    return DataConsistencyReconciler([
        {
            "name": "valid_citizen_reference",
            "type": "foreign_key",
            "table": "complaints",
            "field": "citizen_id",
            "references_table": "citizens",
            "references_field": "id",
        },
        {
            "name": "valid_status_transition",
            "type": "status_transition",
            "table": "complaints",
            "field": "status",
            "previous_field": "previous_status",
            "allowed_transitions": {
                "open": ["assigned", "closed"],
                "assigned": ["resolved"],
            },
        },
    ])


@pytest.fixture
def sample_records():
    return {
        "citizens": [{"id": 1}],
        "complaints": [
            {
                "id": 10,
                "citizen_id": 999,
                "previous_status": "open",
                "status": "resolved",
            },
            {
                "id": 11,
                "citizen_id": 1,
                "previous_status": "open",
                "status": "assigned",
            },
        ],
    }


def test_detects_orphaned_records(reconciler, sample_records):
    report = reconciler.reconcile(sample_records)

    assert report["total_violations"] == 1
    assert report["violations"][0]["type"] == "foreign_key"


def test_detects_invalid_status_transition(reconciler, sample_records):
    report = reconciler.reconcile(sample_records)

    assert any(
        item["type"] == "status_transition"
        for item in report["violations"]
    )


def test_dry_run_does_not_modify_records(reconciler, sample_records):
    original = {
        key: [row.copy() for row in rows]
        for key, rows in sample_records.items()
    }

    reconciler.reconcile(sample_records, dry_run=True)

    assert sample_records == original


def test_controlled_repair_updates_configured_field(monkeypatch):
    monkeypatch.setattr(
        "app.services.reconciliation.audit.record_event",
        lambda **kwargs: {"outcome": kwargs["outcome"]},
    )

    service = DataConsistencyReconciler([
        {
            "name": "repair_reference",
            "type": "foreign_key",
            "table": "complaints",
            "field": "citizen_id",
            "references_table": "citizens",
            "repair": {
                "field": "citizen_id",
                "value": 1,
            },
        }
    ])

    records = {
        "citizens": [{"id": 1}],
        "complaints": [{"id": 10, "citizen_id": 999}],
    }

    report = service.reconcile(records, dry_run=False, actor_id="admin")

    assert records["complaints"][0]["citizen_id"] == 1
    assert report["repaired_count"] == 1


def test_missing_table_is_rejected(reconciler):
    with pytest.raises(ReconciliationError):
        reconciler.reconcile({"complaints": []})


def test_unconfigured_repair_remains_unresolved(reconciler, sample_records):
    report = reconciler.reconcile(sample_records, dry_run=False)

    assert report["repaired_count"] == 0
    assert report["unresolved_count"] == report["total_violations"]
