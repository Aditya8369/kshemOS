import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.tamper_evident_ledger import TamperEvidentLedgerService


def test_idempotent_append_and_verification():
    ledger = TamperEvidentLedgerService(signing_secret="test-secret")
    first = ledger.append_event(
        event_id="evt-1",
        tenant_id="tenant-a",
        partition_key="2026-12",
        actor="officer-1",
        event_type="incident_created",
        occurred_at="2026-12-16T00:00:00Z",
        payload={"incident_id": "INC-1"},
    )
    dup = ledger.append_event(
        event_id="evt-1",
        tenant_id="tenant-a",
        partition_key="2026-12",
        actor="officer-1",
        event_type="incident_created",
        occurred_at="2026-12-16T00:00:00Z",
        payload={"incident_id": "INC-1"},
    )
    assert first["idempotent"] is False
    assert dup["idempotent"] is True
    assert ledger.verify_partition(tenant_id="tenant-a", partition_key="2026-12")["valid"] is True


def test_tampering_detected_and_tenant_isolated():
    ledger = TamperEvidentLedgerService(signing_secret="test-secret")
    ledger.append_event(
        event_id="evt-1",
        tenant_id="tenant-a",
        partition_key="2026-12",
        actor="officer-1",
        event_type="freeze_requested",
        occurred_at="2026-12-16T00:00:00Z",
        payload={"amount": 5000},
    )
    cp = ledger.create_checkpoint(tenant_id="tenant-a", partition_key="2026-12")
    assert cp["head_sequence"] == 1
    ledger._partitions[("tenant-a", "2026-12")][0].payload["amount"] = 999999
    res = ledger.verify_partition(tenant_id="tenant-a", partition_key="2026-12")
    assert res["valid"] is False
    assert res["first_invalid_sequence"] == 1
    assert ledger.verify_partition(tenant_id="tenant-b", partition_key="2026-12")["checked"] == 0
