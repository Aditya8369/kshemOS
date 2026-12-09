from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel

from app.services.trail_tracer import ACCOUNT_PROFILES, trace_money_trail
from app.models import MoneyTrailIngestionRequest
from app.services import legal_notice_service
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    parse_csv_transactions,
    reconstruct_money_trail,
)

router = APIRouter(prefix="/api/trail", tags=["Multi-Hop Money Trail"])
money_trail_router = APIRouter(prefix="/api/money-trail", tags=["Money Trail Analysis"])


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


@money_trail_router.get("/sample-csv")
def get_sample_csv():
    """Return a small, valid CSV sample for the money-trail ingestion workflow."""
    return {"format": "CSV", "csv_data": SAMPLE_MONEY_TRAIL_CSV}


class NoticePreviewRequest(BaseModel):
    case_id: str = DEFAULT_CASE_ID
    officer_name: str = "Inspector R. K. Sharma"
    officer_badge_id: str = "CYBER-INV-7749"
    account_ids: list[str] | None = None
    resting_balance_threshold_inr: float = 0.0


def _select_accounts_for_notice(req: NoticePreviewRequest) -> list[dict]:
    analysis = reconstruct_money_trail(req.case_id, [])
    selected = []
    for node in analysis.nodes:
        if node.node_type == "victim":
            continue
        if req.account_ids and node.account_id not in req.account_ids:
            continue
        if node.resting_balance < req.resting_balance_threshold_inr:
            continue
        selected.append(node.model_dump())
    return selected


@money_trail_router.get("/analysis")
def api_get_money_trail_analysis(case_id: str = Query(default=DEFAULT_CASE_ID)):
    return get_money_trail_analysis(case_id=case_id)


@money_trail_router.post("/ingest")
def api_ingest_transactions(payload: MoneyTrailIngestionRequest):
    return ingest_transactions(payload=payload)


@money_trail_router.get("/section-102-schedule")
def api_get_section_102_schedule(case_id: str = Query(default=DEFAULT_CASE_ID)):
    return get_section_102_schedule(case_id=case_id)


@money_trail_router.get("/nodal-directory")
def get_nodal_directory():
    return legal_notice_service.load_bank_nodal_directory()


@money_trail_router.post("/preview-notice")
def preview_section_102_notice(req: NoticePreviewRequest):
    accounts = _select_accounts_for_notice(req)
    return legal_notice_service.generate_section_102_notice_data(
        case_id=req.case_id,
        accounts=accounts,
        officer_name=req.officer_name,
        officer_badge_id=req.officer_badge_id,
    )


@money_trail_router.post("/generate-notice-pdf")
def generate_section_102_notice_pdf(req: NoticePreviewRequest):
    accounts = _select_accounts_for_notice(req)
    notice_data = legal_notice_service.generate_section_102_notice_data(
        case_id=req.case_id,
        accounts=accounts,
        officer_name=req.officer_name,
        officer_badge_id=req.officer_badge_id,
    )
    pdf_bytes = legal_notice_service.generate_section_102_pdf(notice_data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="Section_102_CrPC_Freeze_Order_{req.case_id}.pdf"'
        },
    )
