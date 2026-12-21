from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.security import Principal, get_current_principal
from app.models import (
    MoneyTrailAnalysisResponse,
    MoneyTrailIngestionRequest,
    NetworkClusterAnalysisResponse,
    PMLASection12STRExportRequest,
    PMLASection12STRResponse,
    Section102CrPCScheduleResponse,
    Section102NoticePreviewResponse,
    Section102PdfGenerationRequest,
)
from app.services import legal_notice_service, money_trail_cases as cases
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    DEFAULT_TRANSACTIONS,
)
from app.services.trail_tracer import ACCOUNT_PROFILES, trace_money_trail

# Legacy multi-hop tracer routes (consumed by MoneyTrailExplorer).
router = APIRouter(prefix="/api/trail", tags=["Multi-Hop Money Trail"])

# Routes consumed by the frontend's 10 money-trail API functions (issue #244).
money_router = APIRouter(prefix="/api/money-trail", tags=["Money Trail Visualizer"])

_SAMPLE_CSV_HEADERS = [
    "utr_number",
    "timestamp_iso",
    "sender_account",
    "sender_bank",
    "sender_ifsc",
    "receiver_account",
    "receiver_bank",
    "receiver_ifsc",
    "amount",
    "txn_type",
]


def _require_case(case_id: str, principal: Principal) -> None:
    if not case_id.strip() or len(case_id) > 128 or case_id != case_id.strip():
        raise HTTPException(422, "Invalid case ID")
    if principal.role == "admin":
        return
    if principal.role not in {"officer", "supervisor"}:
        raise HTTPException(403, "Officer access required")
    if case_id not in principal.case_ids:
        raise HTTPException(404, "Money Trail case not found")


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


@money_router.get("/analysis", response_model=MoneyTrailAnalysisResponse)
def get_money_trail_analysis(
    case_id: str = Query(default=DEFAULT_CASE_ID),
    principal: Principal = Depends(get_current_principal),
) -> MoneyTrailAnalysisResponse:
    _require_case(case_id, principal)
    return cases.analyze_case(case_id)


@money_router.post("/ingest", response_model=MoneyTrailAnalysisResponse)
def ingest_transactions(
    payload: MoneyTrailIngestionRequest,
    principal: Principal = Depends(get_current_principal),
) -> MoneyTrailAnalysisResponse:
    _require_case(payload.case_id, principal)
    return cases.ingest_case(payload)


@money_router.get("/section-102-schedule", response_model=Section102CrPCScheduleResponse)
def get_section_102_schedule(
    case_id: str = Query(default=DEFAULT_CASE_ID),
    principal: Principal = Depends(get_current_principal),
) -> Section102CrPCScheduleResponse:
    _require_case(case_id, principal)
    return cases.analyze_case(case_id).section_102_schedule


@money_router.get("/sample-csv")
def get_sample_csv():
    rows = [",".join(_SAMPLE_CSV_HEADERS)]
    for txn in DEFAULT_TRANSACTIONS:
        rows.append(",".join(str(txn.get(header, "")) for header in _SAMPLE_CSV_HEADERS))
    return {
        "format": "CSV",
        "csv_data": "\n".join(rows),
        "description": "Sample transaction data for the Money Trail visualizer.",
    }


@money_router.get("/nodal-directory")
def get_bank_nodal_directory():
    return legal_notice_service.load_bank_nodal_directory()


@money_router.post("/preview-notice", response_model=Section102NoticePreviewResponse)
def preview_section_102_notice(
    payload: Section102PdfGenerationRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_case(payload.case_id, principal)
    return cases.build_notice(payload)


@money_router.post("/generate-notice-pdf")
def generate_section_102_notice_pdf(
    payload: Section102PdfGenerationRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_case(payload.case_id, principal)
    notice_data = cases.build_notice(payload)
    pdf_bytes = legal_notice_service.generate_section_102_pdf(notice_data)
    filename = f"Section_102_CrPC_Freeze_Order_{payload.case_id}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@money_router.get("/cluster-analysis", response_model=NetworkClusterAnalysisResponse)
def get_network_cluster_analysis(
    case_id: str = Query(default=DEFAULT_CASE_ID),
    principal: Principal = Depends(get_current_principal),
) -> NetworkClusterAnalysisResponse:
    _require_case(case_id, principal)
    return cases.case_clusters(case_id)


@money_router.get("/pmla-str", response_model=PMLASection12STRResponse)
def get_pmla_section_12_str(
    case_id: str = Query(default=DEFAULT_CASE_ID),
    principal: Principal = Depends(get_current_principal),
) -> PMLASection12STRResponse:
    _require_case(case_id, principal)
    return cases.case_report(case_id)


@money_router.post("/pmla-str/export", response_model=PMLASection12STRResponse)
def export_pmla_section_12_str(
    payload: PMLASection12STRExportRequest,
    principal: Principal = Depends(get_current_principal),
) -> PMLASection12STRResponse:
    _require_case(payload.case_id, principal)
    return cases.case_report(payload.case_id, payload)
