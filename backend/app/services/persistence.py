"""Database configuration and SQLAlchemy persistence models."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
import os
import threading
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Float,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


class Base(DeclarativeBase):
    pass


class MoneyTrailCaseRecord(Base):
    __tablename__ = "money_trail_cases"

    case_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    transactions: Mapped[list[dict]] = mapped_column(JSON, nullable=False)


class SecurityEventRecord(Base):
    __tablename__ = "security_events"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SecurityCampaignRecord(Base):
    __tablename__ = "security_campaigns"

    campaign_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SecurityEventAuditRecord(Base):
    __tablename__ = "security_event_audit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class ReportRecord(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class IncidentRecord(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    report_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    opened_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class GuardianAlertRecord(Base):
    __tablename__ = "guardian_alerts"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    citizen_id: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)

    __table_args__ = (Index("ix_guardian_alerts_owner_created", "citizen_id", "created_at"),)


class UrlAnalysisRecord(Base):
    """Persist authenticated URL phishing and reputation analysis history."""

    __tablename__ = "url_analyses"
    __table_args__ = (
        Index("ix_url_analyses_user_created", "user_subject", "created_at"),
        Index("ix_url_analyses_domain", "domain"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    risk_score: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False)
    findings: Mapped[list] = mapped_column(JSON, nullable=False)
    reputation_summary: Mapped[dict] = mapped_column(JSON, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RecoveryJourneyRecord(Base):
    """Persist cybercrime victim recovery journeys owned by authenticated citizens."""

    __tablename__ = "recovery_journeys"
    __table_args__ = (
        Index("ix_recovery_journeys_user_created", "user_subject", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    incident_category: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    financial_loss_occurred: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    account_or_device_compromised: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    official_complaint_submitted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    complaint_reference_number: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    follow_up_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    summary_note: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    actions: Mapped[list["RecoveryActionRecord"]] = relationship(
        back_populates="journey",
        cascade="all, delete-orphan",
        order_by="RecoveryActionRecord.sort_order",
    )
    notes: Mapped[list["RecoveryNoteRecord"]] = relationship(
        back_populates="journey",
        cascade="all, delete-orphan",
        order_by="RecoveryNoteRecord.created_at.desc()",
    )


class RecoveryActionRecord(Base):
    """Persist individual prioritized recovery actions within a recovery journey."""

    __tablename__ = "recovery_actions"
    __table_args__ = (
        Index("ix_recovery_actions_journey_order", "journey_id", "sort_order"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    journey_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("recovery_journeys.id", ondelete="CASCADE"),
        nullable=False,
    )
    action_key: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    steps: Mapped[list] = mapped_column(JSON, nullable=False)
    official_resource_label: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    official_resource_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    kshemos_view_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    kshemos_tool_label: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    journey: Mapped["RecoveryJourneyRecord"] = relationship(back_populates="actions")


class RecoveryNoteRecord(Base):
    """Persist user follow-up notes within a recovery journey."""

    __tablename__ = "recovery_notes"
    __table_args__ = (
        Index("ix_recovery_notes_journey_created", "journey_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    journey_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("recovery_journeys.id", ondelete="CASCADE"),
        nullable=False,
    )
    note_text: Mapped[str] = mapped_column(String(1000), nullable=False)
    follow_up_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    journey: Mapped["RecoveryJourneyRecord"] = relationship(back_populates="notes")


class CyberbullyingCaseRecord(Base):
    """Persist cyberbullying and digital extortion cases owned by authenticated citizens."""

    __tablename__ = "cyberbullying_cases"
    __table_args__ = (
        Index("ix_cyberbullying_cases_user_created", "user_subject", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    recovery_journey_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    incidents: Mapped[list["CyberbullyingIncidentRecord"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CyberbullyingIncidentRecord.created_at",
    )
    evidence_items: Mapped[list["CyberbullyingEvidenceRecord"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CyberbullyingEvidenceRecord.created_at.desc()",
    )


class CyberbullyingIncidentRecord(Base):
    """Persist individual chronological incidents within a cyberbullying/extortion case."""

    __tablename__ = "cyberbullying_incidents"
    __table_args__ = (
        Index("ix_cyberbullying_incidents_case_created", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cyberbullying_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    platform: Mapped[str] = mapped_column(String(80), nullable=False)
    incident_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    account_handle: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    ai_classification: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["CyberbullyingCaseRecord"] = relationship(back_populates="incidents")


class CyberbullyingEvidenceRecord(Base):
    """Persist private evidence metadata linked to the Digital Evidence Vault."""

    __tablename__ = "cyberbullying_evidence"
    __table_args__ = (
        Index("ix_cyberbullying_evidence_case_created", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("cyberbullying_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    vault_artifact_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["CyberbullyingCaseRecord"] = relationship(back_populates="evidence_items")


class ImpersonationCaseRecord(Base):
    """Persist cross-platform digital identity impersonation cases."""

    __tablename__ = "impersonation_cases"
    __table_args__ = (
        Index("ix_impersonation_cases_user_created", "user_subject", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_subject: Mapped[str] = mapped_column(String(128), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    reference_display_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    reference_username: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    reference_bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="new", nullable=False)
    platform_report_reference: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    profiles: Mapped[list["ImpersonationProfileRecord"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="ImpersonationProfileRecord.created_at",
    )
    evidence_items: Mapped[list["ImpersonationEvidenceRecord"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="ImpersonationEvidenceRecord.created_at.desc()",
    )


class ImpersonationProfileRecord(Base):
    """Persist suspicious profiles linked to an impersonation case."""

    __tablename__ = "impersonation_profiles"
    __table_args__ = (
        Index("ix_impersonation_profiles_case", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("impersonation_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    profile_url: Mapped[str] = mapped_column(String(500), nullable=False)
    username: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    bio: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    access_status: Mapped[str] = mapped_column(String(32), default="public", nullable=False)
    similarity_result: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    risk_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), default="Low", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["ImpersonationCaseRecord"] = relationship(back_populates="profiles")


class ImpersonationEvidenceRecord(Base):
    """Persist evidence metadata linked to the Digital Evidence Vault."""

    __tablename__ = "impersonation_evidence"
    __table_args__ = (
        Index("ix_impersonation_evidence_case", "case_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("impersonation_cases.id", ondelete="CASCADE"),
        nullable=False,
    )
    profile_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    vault_artifact_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    case: Mapped["ImpersonationCaseRecord"] = relationship(back_populates="evidence_items")


class ThreatIndicatorRecord(Base):
    """Persist privacy-preserving threat intelligence indicators."""

    __tablename__ = "threat_indicators"
    __table_args__ = (
        UniqueConstraint("fingerprint", name="uq_threat_indicators_fingerprint"),
        Index("ix_threat_indicators_status_expiry", "status", "expires_at"),
        Index("ix_threat_indicators_verification", "verification_status"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    indicator_type: Mapped[str] = mapped_column(String(16), nullable=False)
    value_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    verification_status: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    publisher: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    revoked_at: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)


class IDCounter(Base):
    __tablename__ = "id_counters"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class StaffingRecord(Base):
    __tablename__ = "staffing"

    region: Mapped[str] = mapped_column(String(100), primary_key=True)
    officers_on_duty: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class SyncOperationRecord(Base):
    """Applied offline operations, keyed by actor + client operation ID.

    Replaying a queued operation must return the original result instead of
    mutating the incident a second time.
    """

    __tablename__ = "sync_operations"

    subject: Mapped[str] = mapped_column(String(128), primary_key=True)
    operation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    applied_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class CFCFRMSOutboxRecord(Base):
    """Persistent CFCFRMS (1930) outbox dispatch jobs and bank liaison acknowledgments."""

    __tablename__ = "cfcfrms_outbox_jobs"
    __table_args__ = (
        Index("ix_cfcfrms_outbox_status_retry", "status", "next_retry_at"),
    )

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    acknowledgement_no: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    incident_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")  # PENDING, ACKNOWLEDGED, RETRYING, DLQ
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    liaison_ack: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class EvidenceBlobRecord(Base):
    """Content-addressed evidence blob metadata keyed by SHA-256 hex digest."""

    __tablename__ = "evidence_blobs"
    __table_args__ = (
        UniqueConstraint("storage_key", name="uq_evidence_blobs_storage_key"),
    )

    sha256: Mapped[str] = mapped_column(String(64), primary_key=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)

    evidence_records: Mapped[list["EvidenceRecord"]] = relationship(
        back_populates="blob",
    )


class EvidenceRecord(Base):
    """Durable evidence record backed by SQLAlchemy and content-addressed blob storage."""

    __tablename__ = "evidence_records"
    __table_args__ = (
        CheckConstraint("sha256_hash = blob_sha256", name="ck_evidence_records_sha256_match"),
        Index("ix_evidence_records_case_id", "case_id"),
        Index("ix_evidence_records_incident_id", "incident_id"),
        Index("ix_evidence_records_blob_sha256", "blob_sha256"),
        Index("ix_evidence_records_category", "category"),
        Index("ix_evidence_records_ingested_at", "ingested_at"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    blob_sha256: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_blobs.sha256", ondelete="RESTRICT"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False, default="document")
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="other")
    source: Mapped[str] = mapped_column(String(64), nullable=False, default="citizen_report")
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(
        String(128), nullable=False, default="application/octet-stream"
    )
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_encoding: Mapped[str] = mapped_column(String(16), nullable=False, default="bytes")
    ingested_by: Mapped[str] = mapped_column(String(128), nullable=False)
    officer_name: Mapped[str] = mapped_column(
        String(256), nullable=False, default="Officer Ingest"
    )
    ingested_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False)
    retention_until: Mapped[int] = mapped_column(BigInteger, nullable=False)
    legal_hold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    legal_hold_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    custodial_status: Mapped[str] = mapped_column(String(64), nullable=False, default="vaulted")
    rfc3161_token: Mapped[dict] = mapped_column(JSON, nullable=False)
    tags: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)

    blob: Mapped["EvidenceBlobRecord"] = relationship(
        back_populates="evidence_records",
    )
    custody_events: Mapped[list["EvidenceCustodyEventRecord"]] = relationship(
        back_populates="evidence",
        order_by="EvidenceCustodyEventRecord.sequence_number",
        cascade="all, delete-orphan",
    )


class EvidenceCustodyEventRecord(Base):
    """Durable chain-of-custody event record ordered per evidence item."""

    __tablename__ = "evidence_custody_events"
    __table_args__ = (
        UniqueConstraint("log_id", name="uq_evidence_custody_log_id"),
        UniqueConstraint(
            "evidence_id",
            "sequence_number",
            name="uq_evidence_custody_evidence_seq",
        ),
        Index("ix_evidence_custody_evidence_seq", "evidence_id", "sequence_number"),
        Index("ix_evidence_custody_timestamp", "timestamp"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BigInteger(), "postgresql"),
        primary_key=True,
        autoincrement=True,
    )
    log_id: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("evidence_records.id", ondelete="CASCADE"),
        nullable=False,
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    officer_badge_id: Mapped[str] = mapped_column(String(128), nullable=False)
    officer_name: Mapped[str] = mapped_column(String(256), nullable=False)
    timestamp: Mapped[int] = mapped_column(BigInteger, nullable=False)
    client_ip: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[str] = mapped_column(String(256), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
    integrity_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)

    evidence: Mapped["EvidenceRecord"] = relationship(
        back_populates="custody_events",
    )


class IncidentDomainEventRecord(Base):
    """Transactional domain-event outbox written alongside incident/triage/CRDT commits."""

    __tablename__ = "incident_domain_events"
    __table_args__ = (
        Index("ix_incident_domain_events_channel_id", "channel", "id"),
        Index("ix_incident_domain_events_incident", "incident_id", "id"),
    )

    id: Mapped[int] = mapped_column(
        Integer().with_variant(BigInteger(), "postgresql"),
        primary_key=True,
        autoincrement=True,
    )
    channel: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


_DATABASE_BACKENDS = {"postgres", "postgresql", "sqlite", "db", "database"}


def persistence_backend() -> str:
    return os.getenv("PERSISTENCE_BACKEND", "memory").strip().lower()


def is_database_backend() -> bool:
    return persistence_backend() in _DATABASE_BACKENDS


def database_url() -> str | None:
    url = os.getenv("DATABASE_URL")
    if not url:
        if persistence_backend() == "sqlite":
            db_path = os.getenv("EVIDENCE_DB_PATH", "kshemos.db").strip()
            return f"sqlite:///{db_path}"
        return None

    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)

    return url


def _configure_sqlite_engine(engine) -> None:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=10000")
        cursor.close()


_ENGINE_CACHE_MAXSIZE = 4
_engine_cache_lock = threading.RLock()
_engines_by_url: OrderedDict[str, Any] = OrderedDict()
_session_factories_by_url: dict[str, Any] = {}


def _create_engine_for_url(url: str):
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30.0},
            pool_pre_ping=True,
        )
        _configure_sqlite_engine(engine)
        return engine
    return create_engine(url, pool_pre_ping=True)


def _cached_engine_for_url(url: str):
    with _engine_cache_lock:
        engine = _engines_by_url.get(url)
        if engine is not None:
            _engines_by_url.move_to_end(url)
            return engine

        engine = _create_engine_for_url(url)
        _engines_by_url[url] = engine
        _session_factories_by_url[url] = sessionmaker(
            bind=engine,
            autoflush=False,
            expire_on_commit=False,
        )

        while len(_engines_by_url) > _ENGINE_CACHE_MAXSIZE:
            evicted_url, evicted_engine = _engines_by_url.popitem(last=False)
            _session_factories_by_url.pop(evicted_url, None)
            try:
                evicted_engine.dispose()
            except Exception:
                pass

        return engine


def get_engine():
    url = database_url()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is required when PERSISTENCE_BACKEND=postgres"
        )
    return _cached_engine_for_url(url)


def _cached_session_factory_for_url(url: str):
    with _engine_cache_lock:
        _cached_engine_for_url(url)
        return _session_factories_by_url[url]


@contextmanager
def money_trail_session():
    """Keep local investigations durable even when other demo stores use memory."""
    if database_url() or is_database_backend():
        factory = get_session_factory()
    else:
        factory = _cached_session_factory_for_url("sqlite:///kshemos.db")
    with factory.begin() as session:
        if session.get_bind().dialect.name == "sqlite":
            from sqlalchemy.schema import CreateTable

            session.execute(CreateTable(MoneyTrailCaseRecord.__table__, if_not_exists=True))
        yield session


def get_session_factory():
    url = database_url()
    if not url:
        raise RuntimeError(
            "DATABASE_URL is required when PERSISTENCE_BACKEND=postgres"
        )
    return _cached_session_factory_for_url(url)


def reset_engine_cache() -> None:
    """Dispose all cached SQLAlchemy engines/sessionmakers (used on config changes or test restarts)."""
    with _engine_cache_lock:
        engines = list(_engines_by_url.values())
        _session_factories_by_url.clear()
        _engines_by_url.clear()
    for engine in engines:
        try:
            engine.dispose()
        except Exception:
            pass


def get_session():
    return get_session_factory()()


def init_db() -> None:
    """Initialize database tables for local development and tests."""
    Base.metadata.create_all(bind=get_engine())


def ensure_blob_row(
    session,
    *,
    sha256: str,
    size_bytes: int,
    storage_key: str,
    created_at: int,
) -> EvidenceBlobRecord:
    """Ensure the content-addressed blob row exists and lock it for the active transaction."""
    dialect_name = session.bind.dialect.name if session.bind is not None else ""
    if dialect_name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        statement = (
            pg_insert(EvidenceBlobRecord)
            .values(
                sha256=sha256,
                size_bytes=size_bytes,
                storage_key=storage_key,
                created_at=created_at,
            )
            .on_conflict_do_nothing(index_elements=[EvidenceBlobRecord.sha256])
        )
        session.execute(statement)
    elif dialect_name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        statement = (
            sqlite_insert(EvidenceBlobRecord)
            .values(
                sha256=sha256,
                size_bytes=size_bytes,
                storage_key=storage_key,
                created_at=created_at,
            )
            .on_conflict_do_nothing(index_elements=[EvidenceBlobRecord.sha256])
        )
        session.execute(statement)
    else:
        existing = session.get(EvidenceBlobRecord, sha256)
        if existing is None:
            try:
                with session.begin_nested():
                    session.add(
                        EvidenceBlobRecord(
                            sha256=sha256,
                            size_bytes=size_bytes,
                            storage_key=storage_key,
                            created_at=created_at,
                        )
                    )
                    session.flush()
            except IntegrityError:
                pass

    return session.execute(
        select(EvidenceBlobRecord)
        .where(EvidenceBlobRecord.sha256 == sha256)
        .with_for_update()
    ).scalar_one()


def _allocate_sequence_in_session(session, name: str, start: int = 1) -> int:
    dialect_name = session.bind.dialect.name if session.bind is not None else ""
    if dialect_name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        statement = (
            pg_insert(IDCounter)
            .values(name=name, value=start)
            .on_conflict_do_update(
                index_elements=[IDCounter.name],
                set_={"value": IDCounter.value + 1},
            )
            .returning(IDCounter.value)
        )
        return int(session.execute(statement).scalar_one())

    if dialect_name == "sqlite":
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert

        statement = (
            sqlite_insert(IDCounter)
            .values(name=name, value=start)
            .on_conflict_do_update(
                index_elements=[IDCounter.name],
                set_={"value": IDCounter.value + 1},
            )
            .returning(IDCounter.value)
        )
        return int(session.execute(statement).scalar_one())

    record = session.execute(
        select(IDCounter).where(IDCounter.name == name).with_for_update()
    ).scalar_one_or_none()
    if record is None:
        record = IDCounter(name=name, value=start)
        session.add(record)
        session.flush()
        return int(record.value)
    record.value += 1
    session.flush()
    return int(record.value)


def next_sequence(name: str, start: int = 1, session=None) -> int:
    """Allocate the next integer value for a named counter."""
    if session is not None:
        return _allocate_sequence_in_session(session, name=name, start=start)

    with get_session() as own_session:
        value = _allocate_sequence_in_session(own_session, name=name, start=start)
        own_session.commit()
        return value


def next_id(name: str, prefix: str) -> str:
    """Allocate sequential IDs atomically in the configured database."""
    value = next_sequence(name, start=1)
    return f"{prefix}-{value:04d}"


class SecurityAlertRecord(Base):
    """Durable SIM-Swap / ATO early-warning alert record."""

    __tablename__ = "security_alerts"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_subject: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    dedup_key: Mapped[str] = mapped_column(String(256), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_event_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    recommendations: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="new")
    investigation_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    detected_at: Mapped[str] = mapped_column(String(40), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)


class SecurityAlertDedupRecord(Base):
    """Dedup keys for in-flight alert correlation (defensive duplicate guard)."""

    __tablename__ = "security_alert_dedup"

    dedup_key: Mapped[str] = mapped_column(String(256), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class OfficerAvailabilityRecord(Base):
    """Officer duty status (Available / Busy / Unavailable) owned by command."""

    __tablename__ = "officer_availability"

    officer_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

class InvestigationLineageRecord(Base):
    """Persist source and derived investigation artifact provenance."""

    __tablename__ = "investigation_lineage"
    __table_args__ = (
        Index("ix_investigation_lineage_source", "source_reference"),
        Index("ix_investigation_lineage_created_at", "created_at"),
    )

    artifact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[Optional[str]] = mapped_column(
        String(256), nullable=True
    )
    transformation_operation: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    transformation_version: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True
    )
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    integrity_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict] = mapped_column(
        "metadata", JSON, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class RegionHealthSignalRecord(Base):
    """Persist health observations for service deployment regions."""

    __tablename__ = "region_health_signals"
    __table_args__ = (
        Index("ix_region_health_service_region", "service_name", "region_id"),
        Index("ix_region_health_observed_at", "observed_at"),
    )

    signal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service_name: Mapped[str] = mapped_column(String(128), nullable=False)
    region_id: Mapped[str] = mapped_column(String(128), nullable=False)
    healthy: Mapped[bool] = mapped_column(Boolean, nullable=False)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)


class RegionOwnershipRecord(Base):
    """Persist the current owner and fencing token for each service."""

    __tablename__ = "region_ownership"

    service_name: Mapped[str] = mapped_column(String(128), primary_key=True)
    active_region: Mapped[str] = mapped_column(String(128), nullable=False)
    fencing_token: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=1
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class FailoverDecisionRecord(Base):
    """Preserve the history of failover and failback decisions."""

    __tablename__ = "failover_decisions"
    __table_args__ = (
        Index("ix_failover_decisions_service_created", "service_name", "created_at"),
    )

    decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    service_name: Mapped[str] = mapped_column(String(128), nullable=False)
    previous_region: Mapped[Optional[str]] = mapped_column(
        String(128), nullable=True
    )
    target_region: Mapped[str] = mapped_column(String(128), nullable=False)
    fencing_token: Mapped[int] = mapped_column(BigInteger, nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    quorum_count: Mapped[int] = mapped_column(Integer, nullable=False)
    required_quorum: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class MigrationExecutionRecord(Base):
    """Persist database migration execution and recovery state."""

    __tablename__ = "migration_executions"
    __table_args__ = (
        Index("ix_migration_execution_status", "status"),
        Index("ix_migration_execution_version", "migration_version"),
    )

    migration_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    migration_version: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending"
    )
    checkpoint: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    worker_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rollback_verified: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True

    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class InvestigationLineageEdgeRecord(Base):
    """Persist parent-child dependencies between investigation artifacts."""

    __tablename__ = "investigation_lineage_edges"
    __table_args__ = (
        UniqueConstraint(
            "parent_artifact_id",
            "child_artifact_id",
            name="uq_investigation_lineage_edge",
        ),
        Index("ix_investigation_lineage_child", "child_artifact_id"),
    )

    edge_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    parent_artifact_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("investigation_lineage.artifact_id", ondelete="CASCADE"),
        nullable=False,
    )
    child_artifact_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("investigation_lineage.artifact_id", ondelete="CASCADE"),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class MigrationDependencyRecord(Base):
    """Persist ordered dependencies between database migrations."""

    __tablename__ = "migration_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "migration_id",
            "depends_on_id",
            name="uq_migration_dependency",
        ),
    )

    dependency_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    migration_id: Mapped[str] = mapped_column(
        String(128),
        ForeignKey("migration_executions.migration_id", ondelete="CASCADE"),
        nullable=False,
    )
    depends_on_id: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


class EventDeadLetterRecord(Base):
    """Durable reference to an event that failed during delivery or processing."""

    __tablename__ = "event_dead_letters"
    __table_args__ = (
        Index("ix_event_dead_letters_status", "status"),
        Index("ix_event_dead_letters_retryable", "retryable"),
    )

    event_ref: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_event_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    incident_id: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    original_metadata: Mapped[dict] = mapped_column(JSON, nullable=False)
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False)
    failure_class: Mapped[str] = mapped_column(String(32), nullable=False)
    retryable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    schema_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class EventReplayCheckpointRecord(Base):
    """Durable checkpoint for an isolated event replay execution."""

    __tablename__ = "event_replay_checkpoints"

    replay_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_refs: Mapped[list] = mapped_column(JSON, nullable=False)
    next_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    batch_size: Mapped[int] = mapped_column(Integer, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    schema_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    updated_at: Mapped[int] = mapped_column(BigInteger, nullable=False)


class WorkflowExecutionRecord(Base):
    """Persist the lifecycle of a multi-step workflow."""

    __tablename__ = "workflow_executions"

    workflow_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending"
    )
    current_step_index: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )


    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class WorkflowStepExecutionRecord(Base):
    """Persist execution and compensation state for each workflow step."""

    __tablename__ = "workflow_step_executions"
    __table_args__ = (
        UniqueConstraint(
            "workflow_id",
            "step_key",
            name="uq_workflow_step_key",
        ),
        UniqueConstraint(
            "workflow_id",
            "step_order",
            name="uq_workflow_step_order",
        ),
        Index(
            "ix_workflow_step_status",
            "workflow_id",
            "status",
            "compensation_status",
        ),
    )

    step_execution_id: Mapped[str] = mapped_column(
        String(64), primary_key=True
    )
    workflow_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("workflow_executions.workflow_id", ondelete="CASCADE"),
        nullable=False,
    )
    step_key: Mapped[str] = mapped_column(String(128), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending"
    )
    compensation_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required"
    )
    retryable: Mapped[Optional[bool]] = mapped_column(
        Boolean, nullable=True
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    input_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    output_data: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

