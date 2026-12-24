"""Case-scoped orchestration shared by the Money Trail API."""

import csv
import math
from datetime import datetime

from fastapi import HTTPException

from app.models import (
    MoneyTrailAnalysisResponse,
    MoneyTrailIngestionRequest,
    MoneyTrailTransaction,
    NetworkClusterAnalysisResponse,
    PMLASection12STRExportRequest,
    PMLASection12STRResponse,
    Section102PdfGenerationRequest,
)
from app.services import legal_notice_service
from app.services.money_trail_service import (
    generate_pmla_section_12_str,
    parse_csv_transactions,
    reconstruct_clusters,
    reconstruct_money_trail,
)
from app.services.money_trail_store import load_transactions, save_transactions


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


def ingest_case(payload: MoneyTrailIngestionRequest) -> MoneyTrailAnalysisResponse:
    rows = validated_batch(payload)
    analysis = reconstruct_money_trail(payload.case_id, rows)
    save_transactions(payload.case_id, rows)
    return analysis


def analyze_case(case_id: str) -> MoneyTrailAnalysisResponse:
    return reconstruct_money_trail(case_id, load_transactions(case_id))


def case_clusters(case_id: str) -> NetworkClusterAnalysisResponse:
    return reconstruct_clusters(case_id, load_transactions(case_id))


def case_report(
    case_id: str, options: PMLASection12STRExportRequest | None = None,
) -> PMLASection12STRResponse:
    kwargs = options.model_dump(exclude={"case_id", "include_all_accounts"}) if options else {}
    return generate_pmla_section_12_str(case_id, transactions=load_transactions(case_id), **kwargs)


def _schedule_accounts(payload: Section102PdfGenerationRequest) -> list[dict]:
    schedule = analyze_case(payload.case_id).section_102_schedule
    items = schedule.items
    # None => all accounts (caller omitted filter). Explicit list (even empty)
    # filters to exactly those accounts; never treat [] as "all".
    if payload.account_ids is not None:
        wanted = set(payload.account_ids)
        items = [item for item in items if item.beneficiary_account in wanted]
    if payload.resting_balance_threshold_inr is not None:
        items = [
            item
            for item in items
            if item.seized_amount_resting_inr >= payload.resting_balance_threshold_inr
        ]
    return [item.model_dump() for item in items]


def build_notice(payload: Section102PdfGenerationRequest) -> dict:
    return legal_notice_service.generate_section_102_notice_data(
        case_id=payload.case_id,
        accounts=_schedule_accounts(payload),
        officer_name=payload.officer_name,
        officer_badge_id=payload.officer_badge_id,
        police_station=payload.police_station,
        fir_number=payload.fir_number,
        court_jurisdiction=payload.court_jurisdiction,
        complaint_ref=payload.complaint_ref,
    )
