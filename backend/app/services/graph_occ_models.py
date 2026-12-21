"""SQLAlchemy models for persistent versioned fraud graph OCC store and delta log."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, Float, Index, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.services.persistence import Base


class FraudGraphMetaRow(Base):
    __tablename__ = "fraud_graph_meta"

    graph_id: Mapped[str] = mapped_column(String(64), primary_key=True, default="default")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class FraudGraphNodeRow(Base):
    __tablename__ = "fraud_graph_nodes"

    node_id: Mapped[str] = mapped_column(String(256), primary_key=True)
    jurisdictions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    case_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)


class FraudGraphEdgeRow(Base):
    __tablename__ = "fraud_graph_edges"
    __table_args__ = (
        Index("ix_fraud_graph_edges_jurisdiction", "jurisdiction"),
        Index("ix_fraud_graph_edges_case", "case_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(256), nullable=False)
    target: Mapped[str] = mapped_column(String(256), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(64), nullable=False)
    case_id: Mapped[str] = mapped_column(String(128), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    source_engine: Mapped[str] = mapped_column(String(64), nullable=False, default="manual")
    observed_at: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class FraudGraphDeltaRow(Base):
    __tablename__ = "fraud_graph_deltas"
    __table_args__ = (Index("ix_fraud_graph_deltas_version", "version"),)

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    op_type: Mapped[str] = mapped_column(String(32), nullable=False, default="ADD_EDGE")
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    committed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
