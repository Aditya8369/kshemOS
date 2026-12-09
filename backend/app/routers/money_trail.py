from fastapi import APIRouter, HTTPException, Query

from app.services.trail_tracer import ACCOUNT_PROFILES, trace_money_trail

router = APIRouter(prefix="/api/trail", tags=["Multi-Hop Money Trail"])


@router.get("/accounts")
def list_traceable_accounts():
    return {
        "accounts": [
            {"account_id": acc_id, **meta}
            for acc_id, meta in ACCOUNT_PROFILES.items()
        ]
    }


@router.get("/trace/{source_account}")
def get_money_trail(
    source_account: str,
    target_account: str | None = Query(default=None),
    max_hops: int = Query(default=5, ge=1, le=8),
):
    try:
        return trace_money_trail(
            source_account=source_account,
            target_account=target_account,
            max_hops=max_hops,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

# Money-trail reconstruction, ingestion, and statutory schedule endpoints.
from app.models import MoneyTrailIngestionRequest
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    parse_csv_transactions,
    reconstruct_money_trail,
)

SAMPLE_MONEY_TRAIL_CSV = """utr_number,timestamp_iso,sender_account,sender_bank,sender_ifsc,receiver_account,receiver_bank,receiver_ifsc,amount,txn_type
UTR202611100001,2026-11-10T10:15:00Z,VICTIM-DR-SEN,HDFC Bank,HDFC0001234,ACC-MULE-L1-01,State Bank of India,SBIN0000691,2500000,RTGS
UTR202611100002,2026-11-10T10:30:00Z,VICTIM-COL-KAPOOR,ICICI Bank,ICIC0000007,ACC-MULE-L1-02,Punjab National Bank,PUNB0012300,2050000,RTGS
"""


def get_money_trail_analysis(case_id: str = DEFAULT_CASE_ID):
    """Build the full reconstructed money trail for a case."""
    return reconstruct_money_trail(case_id, [])


def ingest_transactions(payload: MoneyTrailIngestionRequest):
    """Validate and reconstruct a transaction batch supplied as CSV or JSON."""
    format_name = (payload.format or "CSV").strip().upper()
    if format_name == "CSV":
        if not payload.raw_csv:
            raise HTTPException(status_code=400, detail="raw_csv is required for CSV ingestion.")
        transactions = parse_csv_transactions(payload.raw_csv)
    elif format_name in {"JSON", "CFCFRMS_JSON"}:
        if payload.transactions is None:
            raise HTTPException(
                status_code=400,
                detail="transactions are required for CFCFRMS_JSON ingestion.",
            )
        transactions = payload.transactions
    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported money-trail ingestion format: {format_name}",
        )

    if not transactions:
        raise HTTPException(status_code=400, detail="At least one transaction is required.")
    return reconstruct_money_trail(payload.case_id, transactions)


def get_section_102_schedule(case_id: str = DEFAULT_CASE_ID):
    """Generate the Section 102 CrPC / Section 107 BNSS schedule for a case."""
    analysis = reconstruct_money_trail(case_id, [])
    return analysis.section_102_schedule


def get_sample_csv():
    """Return a small, valid CSV sample for the money-trail ingestion workflow."""
    return {"format": "CSV", "csv_data": SAMPLE_MONEY_TRAIL_CSV}
