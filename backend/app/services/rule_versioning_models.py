"""SQLAlchemy models for immutable scam rule-bundle versioning, promotions, and shadow diffs."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class RuleBundleRow(Base):
    __tablename__ = "rule_bundles"

    version: Mapped[str] = mapped_column(String(64), primary_key=True)
    weights: Mapped[dict] = mapped_column(JSON, nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, nullable=False)
    digest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RuleRegistryMetaRow(Base):
    __tablename__ = "rule_registry_meta"

    registry_id: Mapped[str] = mapped_column(String(64), primary_key=True, default="default")
    active_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    pointer_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RulePromotionHistoryRow(Base):
    __tablename__ = "rule_bundle_promotions"
    __table_args__ = (Index("ix_rule_promotions_seq", "seq"),)

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(128), nullable=False, default="system")
    f1: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    fpr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    promoted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RuleShadowDiffRow(Base):
    __tablename__ = "rule_shadow_diffs"
    __table_args__ = (Index("ix_rule_shadow_diffs_candidate", "candidate_version", "evaluated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    baseline_version: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_version: Mapped[str] = mapped_column(String(64), nullable=False)
    input_digest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_predicted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    candidate_predicted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    score_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
