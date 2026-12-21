"""Validated, atomic replacement of case-specific Money Trail snapshots."""

import csv
import math
from datetime import datetime

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.models import MoneyTrailIngestionRequest, MoneyTrailTransaction
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    DEFAULT_TRANSACTIONS,
    parse_csv_transactions,
    reconstruct_money_trail,
)
from app.services.persistence import MoneyTrailCaseRecord, money_trail_session


def load_transactions(case_id: str) -> list[MoneyTrailTransaction]:
    with money_trail_session() as session:
        record = session.get(MoneyTrailCaseRecord, case_id)
        if record is not None:
            rows = record.transactions
        elif case_id == DEFAULT_CASE_ID:
            rows = DEFAULT_TRANSACTIONS
        else:
            raise HTTPException(404, "Money Trail case not found")
        return [MoneyTrailTransaction.model_validate(row) for row in rows]


def validated_batch(payload: MoneyTrailIngestionRequest) -> list[MoneyTrailTransaction]:
    fmt = payload.format.strip().upper()
    if "format" not in payload.model_fields_set and payload.transactions is not None:
        fmt = "JSON"
    if fmt == "CSV" and payload.raw_csv and payload.transactions is None:
        try:
            rows = parse_csv_transactions(payload.raw_csv, strict=True)
        except (ValueError, csv.Error) as exc:
            raise HTTPException(422, "Invalid transaction CSV") from exc
    elif fmt in {"CFCFRMS_JSON", "JSON"} and not payload.raw_csv:
        rows = payload.transactions
    else:
        raise HTTPException(422, "Provide one transaction source matching the format")
    if not rows:
        raise HTTPException(422, "At least one transaction is required")
    for index, row in enumerate(rows, 1):
        try:
            datetime.fromisoformat(row.timestamp_iso.replace("Z", "+00:00"))
        except ValueError as exc:
            raise HTTPException(422, f"Invalid timestamp at row {index}") from exc
        if (
            not math.isfinite(row.amount) or row.amount <= 0
            or not row.sender_account.strip() or not row.receiver_account.strip()
            or not row.utr_number.strip() or not row.timestamp_iso.strip()
        ):
            raise HTTPException(422, f"Invalid transaction at row {index}")
    return rows


def replace_transactions(payload: MoneyTrailIngestionRequest):
    rows = validated_batch(payload)
    analysis = reconstruct_money_trail(payload.case_id, rows)
    with money_trail_session() as session:
        insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
        statement = insert(MoneyTrailCaseRecord).values(
            case_id=payload.case_id,
            transactions=[row.model_dump(mode="json") for row in rows],
        )
        session.execute(statement.on_conflict_do_update(
            index_elements=[MoneyTrailCaseRecord.case_id],
            set_={"transactions": statement.excluded.transactions},
        ))
    return analysis
