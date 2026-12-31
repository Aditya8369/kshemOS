"""Durable background job recovery ledger."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select

from app.services.persistence import Base, get_session, init_db
from sqlalchemy import Column, DateTime, Integer, String, Text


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
