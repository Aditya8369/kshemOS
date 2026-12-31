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
