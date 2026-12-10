from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel

from app.models import (
    MoneyTrailAnalysisResponse,
    MoneyTrailIngestionRequest,
    MoneyTrailTransaction,
    MuleBehavioralArchetype,
    NetworkClusterAnalysisResponse,
    PMLASection12STRExportRequest,
    PMLASection12STRResponse,
    Section102CrPCScheduleResponse,
    Section102NoticePreviewResponse,
    Section102PdfGenerationRequest,
)
from app.services import legal_notice_service
from app.services.fraud_graph import analyze_money_laundering_network
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    DEFAULT_TRANSACTIONS,
    generate_pmla_section_12_str,
    parse_csv_transactions,
    reconstruct_money_trail,
)
from app.services.trail_tracer import ACCOUNT_PROFILES, trace_money_trail
from app.models import MoneyTrailIngestionRequest
from app.services import legal_notice_service
from app.services.money_trail_service import (
    DEFAULT_CASE_ID,
    parse_csv_transactions,
    reconstruct_money_trail,
)

# Legacy multi-hop tracer routes (consumed by MoneyTrailExplorer).
router = APIRouter(prefix="/api/trail", tags=["Multi-Hop Money Trail"])
money_trail_router = APIRouter(prefix="/api/money-trail", tags=["Money Trail Analysis"])

# Routes consumed by the frontend's 10 money-trail API functions (issue #244).
money_router = APIRouter(prefix="/api/money-trail", tags=["Money Trail Visualizer"])

# Case ID -> ingested transactions so a POST /ingest is visible to later GETs
# on this single-process demo server.
_INGESTED_TRANSACTIONS: dict[str, list[MoneyTrailTransaction]] = {}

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


def _transactions_for(case_id: str) -> list[MoneyTrailTransaction]:
    ingested = _INGESTED_TRANSACTIONS.get(case_id)
    if ingested:
        return ingested
    return [MoneyTrailTransaction(**txn) for txn in DEFAULT_TRANSACTIONS]


def _schedule_accounts(payload: Section102PdfGenerationRequest) -> list[dict]:
    schedule = reconstruct_money_trail(
        payload.case_id, _transactions_for(payload.case_id)
    ).section_102_schedule
    items = schedule.items
    if payload.account_ids:
        wanted = set(payload.account_ids)
        items = [item for item in items if item.beneficiary_account in wanted]
    if payload.resting_balance_threshold_inr is not None:
        items = [
            item
            for item in items
            if item.seized_amount_resting_inr >= payload.resting_balance_threshold_inr
        ]
    return [item.model_dump() for item in items]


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
) -> MoneyTrailAnalysisResponse:
    return reconstruct_money_trail(case_id, _transactions_for(case_id))


@money_router.post("/ingest", response_model=MoneyTrailAnalysisResponse)
def ingest_transactions(payload: MoneyTrailIngestionRequest) -> MoneyTrailAnalysisResponse:
    if payload.raw_csv:
        transactions = parse_csv_transactions(payload.raw_csv)
    else:
        transactions = payload.transactions or []

    if transactions:
        _INGESTED_TRANSACTIONS[payload.case_id] = transactions
    else:
        _INGESTED_TRANSACTIONS.pop(payload.case_id, None)

    return reconstruct_money_trail(payload.case_id, _transactions_for(payload.case_id))


@money_router.get("/section-102-schedule", response_model=Section102CrPCScheduleResponse)
def get_section_102_schedule(
    case_id: str = Query(default=DEFAULT_CASE_ID),
) -> Section102CrPCScheduleResponse:
    return reconstruct_money_trail(
        case_id, _transactions_for(case_id)
    ).section_102_schedule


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
def preview_section_102_notice(payload: Section102PdfGenerationRequest):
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


@money_router.post("/generate-notice-pdf")
def generate_section_102_notice_pdf(payload: Section102PdfGenerationRequest):
    notice_data = legal_notice_service.generate_section_102_notice_data(
        case_id=payload.case_id,
        accounts=_schedule_accounts(payload),
        officer_name=payload.officer_name,
        officer_badge_id=payload.officer_badge_id,
        police_station=payload.police_station,
        fir_number=payload.fir_number,
        court_jurisdiction=payload.court_jurisdiction,
        complaint_ref=payload.complaint_ref,
    )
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
) -> NetworkClusterAnalysisResponse:
    analysis = reconstruct_money_trail(case_id, _transactions_for(case_id))
    cluster = analyze_money_laundering_network(
        transaction_records=[
            txn.model_dump() for txn in _transactions_for(case_id)
        ],
        case_id=case_id,
    )

    archetype_detections = [
        MuleBehavioralArchetype(
            account_id=node.account_id,
            archetype_type=archetype,
            severity="CRITICAL" if node.mule_score >= 80 else "HIGH",
            risk_score=node.mule_score,
            matched_signals=[
                f"MuleScore: {node.mule_score:.1f}/100",
                f"Betweenness: {node.betweenness_centrality:.4f}",
            ],
            description=(
                f"Account {node.account_id} identified under behavioral archetype {archetype}"
            ),
            detected_at=cluster["analyzed_at_iso"],
        )
        for node in analysis.nodes
        for archetype in node.detected_archetypes
    ]

    return NetworkClusterAnalysisResponse(
        case_id=cluster["case_id"],
        total_nodes=cluster["total_nodes"],
        total_edges=cluster["total_edges"],
        louvain_communities_count=cluster["louvain_communities_count"],
        modularity_score=cluster["modularity_score"],
        communities=cluster["communities"],
        top_bottlenecks=cluster["top_bottlenecks"],
        archetype_detections=archetype_detections,
        analyzed_at_iso=cluster["analyzed_at_iso"],
    )


@money_router.get("/pmla-str", response_model=PMLASection12STRResponse)
def get_pmla_section_12_str(
    case_id: str = Query(default=DEFAULT_CASE_ID),
) -> PMLASection12STRResponse:
    return generate_pmla_section_12_str(
        case_id, transactions=_transactions_for(case_id)
    )


@money_router.post("/pmla-str/export", response_model=PMLASection12STRResponse)
def export_pmla_section_12_str(
    payload: PMLASection12STRExportRequest,
) -> PMLASection12STRResponse:
    return generate_pmla_section_12_str(
        case_id=payload.case_id,
        reporting_entity_id=payload.reporting_entity_id,
        reporting_entity_name=payload.reporting_entity_name,
        officer_name=payload.officer_name,
        officer_badge_id=payload.officer_badge_id,
        police_station=payload.police_station,
        fir_number=payload.fir_number,
        target_account_ids=payload.target_account_ids,
        transactions=_transactions_for(payload.case_id),
        export_format=payload.export_format,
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
