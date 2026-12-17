"""Persistent region ownership and conflict-safe failover."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import uuid

from sqlalchemy import String, Integer, BigInteger, JSON, select, update
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base, get_session


class RegionControlRecord(Base):
    __tablename__ = "region_control"

    partition_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    primary_region: Mapped[str] = mapped_column(String(100), nullable=False)
    standby_region: Mapped[str] = mapped_column(String(100), nullable=False)
    epoch: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    state: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    replication_lag_ms: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    checkpoint: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RegionAuditRecord(Base):
    __tablename__ = "region_failover_audit"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    partition_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    epoch: Mapped[int] = mapped_column(BigInteger, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RegionOperationRecord(Base):
    __tablename__ = "region_failover_operations"

    partition_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    operation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class RegionConflictRecord(Base):
    __tablename__ = "region_failover_conflicts"

    conflict_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    partition_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    conflict_type: Mapped[str] = mapped_column(String(50), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, nullable=False)
    resolved: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


def now():
    return datetime.now(timezone.utc).isoformat()


class RegionFailoverService:
    @staticmethod
    def _audit(session, partition, action, actor, epoch, metadata=None):
        session.add(RegionAuditRecord(
            id=uuid.uuid4().hex,
            partition_id=partition,
            action=action,
            actor=actor,
            epoch=epoch,
            metadata_json=metadata or {},
            created_at=now(),
        ))

    def initialize(self, partition_id, primary_region, standby_region, actor):
        if not partition_id or not primary_region or not standby_region:
            raise ValueError("Partition and both regions are required")
        if primary_region == standby_region:
            raise ValueError("Primary and standby regions must differ")

        with get_session() as session:
            existing = session.get(RegionControlRecord, partition_id)
            if existing:
                raise ValueError("Partition is already initialized")

            row = RegionControlRecord(
                partition_id=partition_id,
                primary_region=primary_region,
                standby_region=standby_region,
                epoch=1,
                state="active",
                updated_at=now(),
            )
            session.add(row)
            self._audit(session, partition_id, "initialized", actor, 1)
            session.commit()
            return self.status(partition_id)

    def status(self, partition_id):
        with get_session() as session:
            row = session.get(RegionControlRecord, partition_id)
            if not row:
                raise KeyError("Unknown partition")
            return {
                "partition_id": row.partition_id,
                "primary_region": row.primary_region,
                "standby_region": row.standby_region,
                "epoch": row.epoch,
                "state": row.state,
                "replication_lag_ms": row.replication_lag_ms,
                "checkpoint": row.checkpoint,
                "updated_at": row.updated_at,
            }

    def prepare(self, partition_id, expected_epoch, actor):
        with get_session() as session:
            result = session.execute(
                update(RegionControlRecord)
                .where(
                    RegionControlRecord.partition_id == partition_id,
                    RegionControlRecord.epoch == expected_epoch,
                    RegionControlRecord.state == "active",
                )
                .values(state="preparing", updated_at=now())
            )
            if result.rowcount != 1:
                session.rollback()
                raise ValueError("Stale epoch or invalid failover state")
            self._audit(session, partition_id, "prepare", actor, expected_epoch)
            session.commit()
        return self.status(partition_id)

    def promote(self, partition_id, expected_epoch, actor):
        with get_session() as session:
            row = session.get(RegionControlRecord, partition_id)
            if not row:
                raise KeyError("Unknown partition")
            if row.epoch != expected_epoch or row.state != "preparing":
                raise ValueError("Stale epoch or failover is not prepared")

            old_primary = row.primary_region
            new_primary = row.standby_region

            # Atomic compare-and-swap: the new epoch fences old writers.
            result = session.execute(
                update(RegionControlRecord)
                .where(
                    RegionControlRecord.partition_id == partition_id,
                    RegionControlRecord.epoch == expected_epoch,
                    RegionControlRecord.state == "preparing",
                )
                .values(
                    primary_region=new_primary,
                    standby_region=old_primary,
                    epoch=expected_epoch + 1,
                    state="promoted",
                    updated_at=now(),
                )
            )
            if result.rowcount != 1:
                session.rollback()
                raise ValueError("Concurrent promotion or stale epoch")

            self._audit(
                session, partition_id, "promote", actor,
                expected_epoch + 1,
                {"previous_primary": old_primary, "new_primary": new_primary},
            )
            session.commit()
        return self.status(partition_id)

    def verify(self, partition_id, expected_epoch, actor):
        with get_session() as session:
            result = session.execute(
                update(RegionControlRecord)
                .where(
                    RegionControlRecord.partition_id == partition_id,
                    RegionControlRecord.epoch == expected_epoch,
                    RegionControlRecord.state == "promoted",
                )
                .values(state="active", updated_at=now())
            )
            if result.rowcount != 1:
                session.rollback()
                raise ValueError("Cannot verify: stale epoch or invalid state")
            self._audit(session, partition_id, "verify", actor, expected_epoch)
            session.commit()
        return self.status(partition_id)

    def rollback(self, partition_id, expected_epoch, actor):
        with get_session() as session:
            row = session.get(RegionControlRecord, partition_id)
            if not row:
                raise KeyError("Unknown partition")
            if row.epoch != expected_epoch or row.state not in ("preparing", "promoted"):
                raise ValueError("Cannot rollback: stale epoch or invalid state")

            if row.state == "preparing":
                result = session.execute(
                    update(RegionControlRecord)
                    .where(
                        RegionControlRecord.partition_id == partition_id,
                        RegionControlRecord.epoch == expected_epoch,
                        RegionControlRecord.state == "preparing",
                    )
                    .values(state="active", updated_at=now())
                )
            else:
                old_primary = row.primary_region
                old_standby = row.standby_region
                result = session.execute(
                    update(RegionControlRecord)
                    .where(
                        RegionControlRecord.partition_id == partition_id,
                        RegionControlRecord.epoch == expected_epoch,
                        RegionControlRecord.state == "promoted",
                    )
                    .values(
                        primary_region=old_standby,
                        standby_region=old_primary,
                        epoch=expected_epoch + 1,
                        state="active",
                        updated_at=now(),
                    )
                )

            if result.rowcount != 1:
                session.rollback()
                raise ValueError("Concurrent rollback or stale epoch")
            self._audit(session, partition_id, "rollback", actor, expected_epoch)
            session.commit()
        return self.status(partition_id)

    def update_replication(self, partition_id, expected_epoch, lag_ms, checkpoint, actor):
        if lag_ms < 0:
            raise ValueError("Replication lag cannot be negative")
        with get_session() as session:
            result = session.execute(
                update(RegionControlRecord)
                .where(
                    RegionControlRecord.partition_id == partition_id,
                    RegionControlRecord.epoch == expected_epoch,
                )
                .values(
                    replication_lag_ms=lag_ms,
                    checkpoint=checkpoint,
                    updated_at=now(),
                )
            )
            if result.rowcount != 1:
                session.rollback()
                raise ValueError("Stale epoch or unknown partition")
            self._audit(
                session, partition_id, "replication_checkpoint",
                actor, expected_epoch, {"lag_ms": lag_ms, "checkpoint": checkpoint},
            )
            session.commit()
        return self.status(partition_id)

    def accept_operation(self, partition_id, expected_epoch, operation_id, payload):
        if not operation_id:
            raise ValueError("Idempotency operation_id is required")
        with get_session() as session:
            row = session.get(RegionControlRecord, partition_id)
            if not row:
                raise KeyError("Unknown partition")
            if row.epoch != expected_epoch or row.state != "active":
                raise ValueError("STALE_WRITER: active ownership epoch required")

            existing = session.get(
                RegionOperationRecord, (partition_id, operation_id)
            )
            if existing:
                if existing.payload != payload:
                    raise ValueError("IDEMPOTENCY_CONFLICT: operation ID payload differs")
                return {"accepted": True, "replayed": True, "epoch": expected_epoch}

            session.add(RegionOperationRecord(
                partition_id=partition_id,
                operation_id=operation_id,
                payload=payload,
                created_at=now(),
            ))
            session.commit()
            return {"accepted": True, "replayed": False, "epoch": expected_epoch}

    def record_conflict(self, partition_id, conflict_type, details, actor):
        with get_session() as session:
            row = session.get(RegionControlRecord, partition_id)
            if not row:
                raise KeyError("Unknown partition")
            conflict_id = uuid.uuid4().hex
            session.add(RegionConflictRecord(
                conflict_id=conflict_id,
                partition_id=partition_id,
                conflict_type=conflict_type,
                details=details,
                created_at=now(),
            ))
            self._audit(
                session, partition_id, "conflict_recorded", actor,
                row.epoch, {"conflict_id": conflict_id, "type": conflict_type},
            )
            session.commit()
            return {"conflict_id": conflict_id, "resolved": False}

    def list_conflicts(self, partition_id):
        with get_session() as session:
            rows = session.scalars(
                select(RegionConflictRecord)
                .where(RegionConflictRecord.partition_id == partition_id)
                .order_by(RegionConflictRecord.created_at.desc())
            ).all()
            return [
                {
                    "conflict_id": r.conflict_id,
                    "type": r.conflict_type,
                    "details": r.details,
                    "resolved": bool(r.resolved),
                    "created_at": r.created_at,
                }
                for r in rows
            ]


region_failover_service = RegionFailoverService()
