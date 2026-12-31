from concurrent.futures import ThreadPoolExecutor

import pytest

from app.services import persistence
from app.services import job_recovery_ledger as ledger


@pytest.fixture
def lock_database(tmp_path, monkeypatch):
    database = tmp_path / "distributed-locks.db"
    monkeypatch.setenv("PERSISTENCE_BACKEND", "sqlite")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database}")
    persistence.reset_engine_cache()
    ledger.init_db()

    yield

    persistence.reset_engine_cache()


def test_only_one_worker_acquires_task_lock(lock_database):
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda worker: ledger.acquire_task_lock(
                    "daily-report", worker, 30
                ),
                [f"worker-{i}" for i in range(8)],
            )
        )

    acquired = [result for result in results if result is not None]
    assert len(acquired) == 1


def test_expired_lock_can_be_recovered(lock_database):
    first = ledger.acquire_task_lock("cleanup", "worker-a", 30)
    assert first is not None

    with persistence.get_session() as session:
        lock = session.get(ledger.ScheduledTaskLockRecord, "cleanup")
        from datetime import datetime, timedelta, timezone
        lock.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()

    second = ledger.acquire_task_lock("cleanup", "worker-b", 30)

    assert second is not None
    assert second["worker_id"] == "worker-b"
    assert second["fencing_token"] > first["fencing_token"]


def test_worker_cannot_release_another_workers_lock(lock_database):
    lock = ledger.acquire_task_lock("backup", "worker-a", 30)
    assert lock is not None

    released = ledger.release_task_lock(
        "backup", "worker-b", lock["owner_token"], lock["fencing_token"]
    )

    assert released is False
    assert ledger.verify_task_lock(
        "backup", "worker-a", lock["owner_token"], lock["fencing_token"]
    )


def test_owner_can_release_own_lock(lock_database):
    lock = ledger.acquire_task_lock("sync", "worker-a", 30)

    assert ledger.release_task_lock(
        "sync", "worker-a", lock["owner_token"], lock["fencing_token"]
    )

    assert not ledger.verify_task_lock(
        "sync", "worker-a", lock["owner_token"], lock["fencing_token"]
    )


def test_expired_lock_owner_cannot_verify(lock_database):
    lock = ledger.acquire_task_lock("archive", "worker-a", 30)

    with persistence.get_session() as session:
        from datetime import datetime, timedelta, timezone
        record = session.get(ledger.ScheduledTaskLockRecord, "archive")
        record.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        session.commit()

    assert not ledger.verify_task_lock(
        "archive", "worker-a", lock["owner_token"], lock["fencing_token"]
    )
