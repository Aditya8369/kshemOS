"""Durable background job recovery ledger."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import Column, DateTime, Integer, String, Text, select, update
from sqlalchemy.exc import IntegrityError

from app.services.persistence import Base, get_session, init_db


class BackgroundJobRecoveryRecord(Base):
    __tablename__ = "background_job_recovery"

    job_id = Column(String(64), primary_key=True)
    status = Column(String(20), nullable=False, default="pending")
    checkpoint = Column(Text, nullable=True)
    worker_id = Column(String(128), nullable=True)
    fencing_token = Column(Integer, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False)


def create_job(checkpoint=None):
    init_db()
    job_id = f"job-{uuid4().hex}"
    now = datetime.now(timezone.utc)

    with get_session() as session:
        session.add(
            BackgroundJobRecoveryRecord(
                job_id=job_id,
                status="pending",
                checkpoint=checkpoint,
                fencing_token=0,
                attempts=0,
                updated_at=now,
            )
        )
        session.commit()

    return job_id


def claim_job(job_id, worker_id, lease_seconds=60):
    if not worker_id or lease_seconds <= 0:
        raise ValueError("A worker ID and positive lease duration are required")

    init_db()
    now = datetime.now(timezone.utc)

    with get_session() as session:
        job = session.scalar(
            select(BackgroundJobRecoveryRecord)
            .where(BackgroundJobRecoveryRecord.job_id == job_id)
            .with_for_update()
        )

        if job is None:
            return None

        if job.status in {"completed", "failed"}:
            return None

        if job.lease_expires_at and job.lease_expires_at > now:
            return None

        job.worker_id = worker_id
        job.fencing_token += 1
        job.attempts += 1
        job.status = "running"
        job.lease_expires_at = now + timedelta(seconds=lease_seconds)
        job.updated_at = now

        session.commit()

        return {
            "job_id": job.job_id,
            "worker_id": job.worker_id,
            "fencing_token": job.fencing_token,
            "checkpoint": job.checkpoint,
        }


def save_checkpoint(job_id, worker_id, fencing_token, checkpoint):
    init_db()

    with get_session() as session:
        job = session.scalar(
            select(BackgroundJobRecoveryRecord)
            .where(BackgroundJobRecoveryRecord.job_id == job_id)
            .with_for_update()
        )

        if (
            job is None
            or job.status != "running"
            or job.worker_id != worker_id
            or job.fencing_token != fencing_token
            or job.lease_expires_at is None
            or job.lease_expires_at <= datetime.now(timezone.utc)
        ):
            return False

        job.checkpoint = checkpoint
        job.updated_at = datetime.now(timezone.utc)
        session.commit()
        return True


class BackgroundJobDeadLetterRecord(Base):
    """Persist jobs that exhausted their execution retry limit."""

    __tablename__ = "background_job_dead_letters"

    job_id = Column(String(64), primary_key=True)
    checkpoint = Column(Text, nullable=True)
    attempts = Column(Integer, nullable=False)
    last_error = Column(Text, nullable=False)
    failed_at = Column(DateTime(timezone=True), nullable=False)
    retry_job_id = Column(String(64), nullable=True)


def fail_job(job_id, worker_id, fencing_token, error, max_attempts=3):
    """Retry a failed job or move it to the dead-letter queue."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be positive")

    init_db()
    now = datetime.now(timezone.utc)

    with get_session() as session:
        job = session.scalar(
            select(BackgroundJobRecoveryRecord)
            .where(BackgroundJobRecoveryRecord.job_id == job_id)
            .with_for_update()
        )

        if (
            job is None
            or job.status != "running"
            or job.worker_id != worker_id
            or job.fencing_token != fencing_token
        ):
            return False

        job.worker_id = None
        job.lease_expires_at = None
        job.updated_at = now

        if job.attempts >= max_attempts:
            job.status = "failed"
            session.add(
                BackgroundJobDeadLetterRecord(
                    job_id=job.job_id,
                    checkpoint=job.checkpoint,
                    attempts=job.attempts,
                    last_error=str(error),
                    failed_at=now,
                )
            )
            result = "dead_letter"
        else:
            job.status = "pending"
            result = "retry"

        session.commit()
        return result


def list_dead_letter_jobs():
    """Return failed jobs awaiting administrative inspection or replay."""
    init_db()

    with get_session() as session:
        records = session.scalars(
            select(BackgroundJobDeadLetterRecord).order_by(
                BackgroundJobDeadLetterRecord.failed_at.desc()
            )
        ).all()

        return [
            {
                "job_id": item.job_id,
                "checkpoint": item.checkpoint,
                "attempts": item.attempts,
                "last_error": item.last_error,
                "failed_at": item.failed_at,
                "retry_job_id": item.retry_job_id,
            }
            for item in records
        ]


def retry_dead_letter_job(job_id):
    """Create one traceable recovery execution for a dead-lettered job."""
    init_db()
    now = datetime.now(timezone.utc)

    with get_session() as session:
        record = session.scalar(
            select(BackgroundJobDeadLetterRecord)
            .where(BackgroundJobDeadLetterRecord.job_id == job_id)
            .with_for_update()
        )

        if record is None:
            return None

        # Repeated admin requests return the existing replay job.
        if record.retry_job_id:
            return record.retry_job_id

        retry_job_id = f"job-{uuid4().hex}"
        session.add(
            BackgroundJobRecoveryRecord(
                job_id=retry_job_id,
                status="pending",
                checkpoint=record.checkpoint,
                fencing_token=0,
                attempts=0,
                updated_at=now,
            )
        )
        record.retry_job_id = retry_job_id
        session.commit()
        return retry_job_id


class ScheduledTaskLockRecord(Base):
    """Persist distributed leases for scheduled background tasks."""

    __tablename__ = "scheduled_task_locks"

    task_name = Column(String(200), primary_key=True)
    worker_id = Column(String(128), nullable=False)
    owner_token = Column(String(64), nullable=False)
    fencing_token = Column(Integer, nullable=False, default=1)
    lease_expires_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


def _lock_payload(lock):
    return {
        "task_name": lock.task_name,
        "worker_id": lock.worker_id,
        "owner_token": lock.owner_token,
        "fencing_token": lock.fencing_token,
        "lease_expires_at": lock.lease_expires_at,
    }


def acquire_task_lock(task_name, worker_id, lease_seconds=60):
    """Atomically acquire a task lease or recover an expired lease."""
    if not task_name or not worker_id or lease_seconds <= 0:
        raise ValueError("Task name, worker ID and positive lease duration are required")

    init_db()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=lease_seconds)
    owner_token = uuid4().hex

    with get_session() as session:
        result = session.execute(
            update(ScheduledTaskLockRecord)
            .where(
                ScheduledTaskLockRecord.task_name == task_name,
                ScheduledTaskLockRecord.lease_expires_at <= now,
            )
            .values(
                worker_id=worker_id,
                owner_token=owner_token,
                fencing_token=ScheduledTaskLockRecord.fencing_token + 1,
                lease_expires_at=expires_at,
                updated_at=now,
            )
        )

        if result.rowcount == 1:
            session.commit()
            lock = session.get(ScheduledTaskLockRecord, task_name)
            return _lock_payload(lock)

        if session.get(ScheduledTaskLockRecord, task_name) is not None:
            return None

        lock = ScheduledTaskLockRecord(
            task_name=task_name,
            worker_id=worker_id,
            owner_token=owner_token,
            fencing_token=1,
            lease_expires_at=expires_at,
            updated_at=now,
        )
        session.add(lock)

        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            return None

        return _lock_payload(lock)


def verify_task_lock(task_name, worker_id, owner_token, fencing_token):
    """Verify that the caller still owns an unexpired task lease."""
    init_db()
    now = datetime.now(timezone.utc)

    with get_session() as session:
        lock = session.get(ScheduledTaskLockRecord, task_name)

        return bool(
            lock is not None
            and lock.worker_id == worker_id
            and lock.owner_token == owner_token
            and lock.fencing_token == fencing_token
            and lock.lease_expires_at is not None
            and lock.lease_expires_at > now
        )


def release_task_lock(task_name, worker_id, owner_token, fencing_token):
    """Release a lease only when all ownership credentials match."""
    init_db()

    with get_session() as session:
        result = session.execute(
            update(ScheduledTaskLockRecord)
            .where(
                ScheduledTaskLockRecord.task_name == task_name,
                ScheduledTaskLockRecord.worker_id == worker_id,
                ScheduledTaskLockRecord.owner_token == owner_token,
                ScheduledTaskLockRecord.fencing_token == fencing_token,
            )
            .values(
                lease_expires_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        session.commit()
        return result.rowcount == 1


def get_task_lock(task_name):
    """Return the current persisted lease details, if present."""
    init_db()

    with get_session() as session:
        lock = session.get(ScheduledTaskLockRecord, task_name)
        return _lock_payload(lock) if lock is not None else None