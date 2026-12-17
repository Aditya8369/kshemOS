from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
import pytest

from app.services.persistence import Base
from app.services import region_failover as module


@pytest.fixture
def service(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    TestingSession = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    monkeypatch.setattr(
        module,
        "get_session",
        lambda: TestingSession(),
    )

    yield module.RegionFailoverService()
    engine.dispose()


def initialized(service):
    return service.initialize(
        "partition-1", "region-a", "region-b", "operator"
    )


def test_initialize_and_status(service):
    status = initialized(service)

    assert status["primary_region"] == "region-a"
    assert status["standby_region"] == "region-b"
    assert status["epoch"] == 1
    assert status["state"] == "active"


def test_initialize_rejects_same_regions(service):
    with pytest.raises(ValueError):
        service.initialize("p1", "region-a", "region-a", "operator")


def test_initialize_rejects_duplicate_partition(service):
    initialized(service)

    with pytest.raises(ValueError):
        initialized(service)


def test_unknown_partition_raises(service):
    with pytest.raises(KeyError):
        service.status("missing")


def test_prepare_promote_verify_lifecycle(service):
    initialized(service)

    prepared = service.prepare("partition-1", 1, "operator")
    assert prepared["state"] == "preparing"

    promoted = service.promote("partition-1", 1, "operator")
    assert promoted["primary_region"] == "region-b"
    assert promoted["standby_region"] == "region-a"
    assert promoted["epoch"] == 2
    assert promoted["state"] == "promoted"

    verified = service.verify("partition-1", 2, "operator")
    assert verified["state"] == "active"
    assert verified["epoch"] == 2


def test_stale_epoch_cannot_prepare_or_promote(service):
    initialized(service)

    with pytest.raises(ValueError):
        service.prepare("partition-1", 99, "operator")

    service.prepare("partition-1", 1, "operator")
    service.promote("partition-1", 1, "operator")

    with pytest.raises(ValueError):
        service.promote("partition-1", 1, "operator")


def test_stale_writer_rejected_after_promotion(service):
    initialized(service)

    service.prepare("partition-1", 1, "operator")
    service.promote("partition-1", 1, "operator")

    with pytest.raises(ValueError, match="STALE_WRITER"):
        service.accept_operation(
            "partition-1", 1, "operation-1", {"status": "open"}
        )


def test_idempotent_operation_replay(service):
    initialized(service)
    payload = {"incident_id": "INC-1", "status": "open"}

    first = service.accept_operation(
        "partition-1", 1, "operation-1", payload
    )
    second = service.accept_operation(
        "partition-1", 1, "operation-1", payload
    )

    assert first["accepted"] is True
    assert first["replayed"] is False
    assert second["accepted"] is True
    assert second["replayed"] is True


def test_idempotency_conflict_rejected(service):
    initialized(service)

    service.accept_operation(
        "partition-1", 1, "operation-1", {"status": "open"}
    )

    with pytest.raises(ValueError, match="IDEMPOTENCY_CONFLICT"):
        service.accept_operation(
            "partition-1", 1, "operation-1", {"status": "closed"}
        )


def test_operation_requires_idempotency_key(service):
    initialized(service)

    with pytest.raises(ValueError):
        service.accept_operation("partition-1", 1, "", {"status": "open"})


def test_replication_checkpoint_update(service):
    initialized(service)

    result = service.update_replication(
        "partition-1", 1, 125, "checkpoint-42", "operator"
    )

    assert result["replication_lag_ms"] == 125
    assert result["checkpoint"] == "checkpoint-42"


def test_negative_replication_lag_rejected(service):
    initialized(service)

    with pytest.raises(ValueError):
        service.update_replication(
            "partition-1", 1, -1, "checkpoint", "operator"
        )


def test_conflict_is_recorded_and_visible(service):
    initialized(service)

    created = service.record_conflict(
        "partition-1",
        "incident_status",
        {"local": "open", "remote": "closed"},
        "operator",
    )

    conflicts = service.list_conflicts("partition-1")

    assert len(conflicts) == 1
    assert conflicts[0]["conflict_id"] == created["conflict_id"]
    assert conflicts[0]["type"] == "incident_status"
    assert conflicts[0]["details"]["local"] == "open"
    assert conflicts[0]["resolved"] is False


def test_rollback_from_preparing(service):
    initialized(service)

    service.prepare("partition-1", 1, "operator")
    result = service.rollback("partition-1", 1, "operator")

    assert result["state"] == "active"
    assert result["epoch"] == 1
    assert result["primary_region"] == "region-a"


def test_rollback_after_promotion_fences_old_epoch(service):
    initialized(service)

    service.prepare("partition-1", 1, "operator")
    service.promote("partition-1", 1, "operator")

    result = service.rollback("partition-1", 2, "operator")

    assert result["state"] == "active"
    assert result["epoch"] == 3
    assert result["primary_region"] == "region-a"
    assert result["standby_region"] == "region-b"

    with pytest.raises(ValueError, match="STALE_WRITER"):
        service.accept_operation(
            "partition-1", 2, "old-operation", {"status": "open"}
        )


def test_failover_transitions_are_audited(service):
    initialized(service)
    service.prepare("partition-1", 1, "operator")
    service.promote("partition-1", 1, "operator")
    service.verify("partition-1", 2, "operator")

    with module.get_session() as session:
        actions = session.scalars(
            select(module.RegionAuditRecord.action)
            .where(module.RegionAuditRecord.partition_id == "partition-1")
        ).all()

    assert actions == ["initialized", "prepare", "promote", "verify"]
