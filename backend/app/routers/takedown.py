"""
FastAPI Router for Automated Registrar & Hosting Abuse Takedown Notice Generator.
Prefix: /api/takedown
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Path

from app.models import (
    BrandHomoglyphDetection,
    CtLogIngestRequest,
    DomainScrapeRequest,
    OneTapTakedownRequisitionRequest,
    OneTapTakedownRequisitionResponse,
    PhishingScrapeResult,
    ProtectedBrandDirectoryResponse,
    TakedownNoticeRecord,
    TakedownNoticeRequest,
    TakedownNoticeStatusUpdateRequest,
    TakedownStatsResponse,
)
from app.services import takedown_service
from app.services.takedown_evidence_sla import (
    build_takedown_evidence_package,
    evaluate_takedown_sla,
)

router = APIRouter(prefix="/api/takedown", tags=["Abuse Takedown Notice Generator"])


@router.post("/generate", response_model=TakedownNoticeRecord)
def generate_takedown_notice_endpoint(payload: TakedownNoticeRequest):
    """
    Resolves DNS/WHOIS records, correlates hosting providers and registrars,
    formats an RFC-compliant takedown notice with certified CERT-In references,
    and seals the package in the Evidence Vault.
    """
    try:
        return takedown_service.generate_takedown_notice(payload)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Takedown generation error: {exc}")


@router.get("/notices", response_model=List[TakedownNoticeRecord])
def list_takedown_notices_endpoint(
    status: Optional[str] = None,
    limit: int = 50,
):
    """
    Returns history of takedown notices, optionally filtered by status (DISPATCHED, UNDER_REVIEW, etc.).
    """
    return takedown_service.list_takedown_notices(status=status, limit=limit)


@router.get("/notices/{notice_id}", response_model=TakedownNoticeRecord)
def get_takedown_notice_endpoint(
    notice_id: str = Path(..., description="Unique notice identifier e.g. ABUSE-2026-1001"),
):
    """
    Retrieve full details, RFC email body, DNS telemetry, and lifecycle events for a notice.
    """
    result = takedown_service.get_takedown_notice(notice_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Takedown notice {notice_id} not found.")
    return result


@router.post("/notices/{notice_id}/status", response_model=TakedownNoticeRecord)
def update_takedown_status_endpoint(
    notice_id: str = Path(..., description="Takedown notice identifier"),
    payload: TakedownNoticeStatusUpdateRequest = ...,
):
    """
    Update takedown notice lifecycle status (e.g. UNDER_REVIEW, DOMAIN_SUSPENDED, SLA_BREACHED).
    """
    updated = takedown_service.update_takedown_status(notice_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Takedown notice {notice_id} not found.")
    return updated


@router.post("/notices/{notice_id}/check-dns")
def check_domain_dns_endpoint(
    notice_id: str = Path(..., description="Takedown notice identifier"),
):
    """
    Probes DNS resolution and online status for the flagged domain.
    Notifies investigating officers if the domain went offline (NXDOMAIN) or nameservers churned.
    """
    probe_result = takedown_service.probe_domain_status(notice_id)
    if not probe_result:
        raise HTTPException(status_code=404, detail=f"Takedown notice {notice_id} not found.")
    return probe_result


@router.post("/{notice_id}/dispatch-api")
@router.post("/notices/{notice_id}/dispatch-api")
def dispatch_takedown_api_endpoint(
    notice_id: str = Path(..., description="Takedown notice identifier e.g. ABUSE-2026-1001"),
):
    """
    Automated Abuse Dispatch API Integration:
    Queries detected provider (Cloudflare, Safe Browsing, CERT-In) and dispatches
    API abuse reports and PGP-encrypted XML packages.
    """
    result = takedown_service.dispatch_takedown_api(notice_id)
    if not result:
        raise HTTPException(status_code=404, detail=f"Takedown notice {notice_id} not found.")
    return result


@router.post("/poll-all")
def poll_all_takedowns_endpoint():
    """
    Triggers an automated polling sweep across all active takedown notices,
    probing HTTP 404/403/NXDOMAIN states and updating suspended domains.
    """
    return takedown_service.poll_all_domains_once()


@router.get("/stats", response_model=TakedownStatsResponse)
def get_takedown_stats_endpoint():
    """
    Aggregated operational statistics: total notices dispatched, active under review,
    domains suspended, SLA breaches, and offline domains detected.
    """
    return takedown_service.get_takedown_stats()


# =============================================================================
# BRAND HOMOGLYPH TYPOSQUATTING RADAR & PHISHING SCRAPER ENDPOINTS
# =============================================================================

@router.get("/radar/live-feed", response_model=List[BrandHomoglyphDetection])
def get_radar_live_feed_endpoint():
    """
    Returns live feed of Certificate Transparency (CT) log detections flagged
    for high Damerau-Levenshtein proximity, homoglyph substitutions, or combosquatting
    against 50+ curated Indian banking and government institutions.
    """
    return takedown_service.list_radar_detections()


@router.post("/radar/ingest-ct-entry", response_model=Optional[BrandHomoglyphDetection])
def ingest_ct_log_entry_endpoint(payload: CtLogIngestRequest):
    """
    Simulates or receives an inbound Certificate Transparency log certificate entry.
    Flags suspicious domains, calculates proximity metrics, and triggers headless scraping.
    """
    try:
        return takedown_service.ingest_ct_log_entry(
            domain=payload.domain,
            issuer=payload.issuer or "Let's Encrypt Authority X3",
            auto_scrape=payload.auto_scrape,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"CT Log ingestion error: {exc}")


@router.post("/radar/scrape-domain", response_model=PhishingScrapeResult)
def scrape_phishing_domain_endpoint(payload: DomainScrapeRequest):
    """
    Triggers automated headless crawler to inspect a phishing domain:
    - Takes forensic full-page DOM evidence screenshot.
    - Extracts credential input forms (NetBanking, OTP, Cards, Aadhaar, PAN).
    - Extracts backend C2 exfiltration drop endpoints (Telegram Bot API, PHP drops).
    - Generates Section 63 BSA cryptographic SHA-256 fingerprint.
    """
    try:
        return takedown_service.headless_phishing_scraper(
            target_domain_or_url=payload.domain_or_url,
            brand_hint=payload.brand_hint,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Headless scraping error: {exc}")


@router.post("/radar/one-tap-takedown", response_model=OneTapTakedownRequisitionResponse)
def one_tap_takedown_endpoint(payload: OneTapTakedownRequisitionRequest):
    """
    1-Tap Takedown Requisition Pipeline:
    Converts a radar-flagged domain into an official certified takedown notice.
    Pre-fills abuse emails, CERT-In CC, forensic SHA-256 DOM hash, and evidence package.
    """
    try:
        return takedown_service.one_tap_takedown_pipeline(payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"1-Tap takedown error: {exc}")


@router.post("/radar/{detection_id}/one-tap-takedown", response_model=OneTapTakedownRequisitionResponse)
def one_tap_takedown_by_id_endpoint(
    detection_id: str = Path(..., description="Radar detection identifier"),
):
    """
    1-Tap Takedown Requisition Pipeline (Path ID variant):
    Converts a radar-flagged domain into an official certified takedown notice.
    """
    try:
        req = OneTapTakedownRequisitionRequest(detection_id=detection_id)
        return takedown_service.one_tap_takedown_pipeline(req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"1-Tap takedown error: {exc}")


@router.get("/radar/protected-brands", response_model=ProtectedBrandDirectoryResponse)
def get_protected_brands_directory_endpoint():
    """
    Returns the curated directory of 50+ Indian banking, payment, and statutory government institutions
    actively monitored under the Brand Homoglyph Typosquatting Radar.
    """
    return takedown_service.get_protected_brands_directory()
@router.get("/extension-rules")
def get_takedown_extension_rules_endpoint():
    """
    Compiles declarativeNetRequest rules from active takedown records for the
    Citizen Digital Safety Guardian browser extension.
    """
    from app.services import extension_guardian
    return extension_guardian.compile_declarative_rules()


@router.get("/overdue")
def get_overdue_takedowns_endpoint():
    """
    Return all SLA-breached or overdue takedown notices with auto-drafted
    follow-up escalation emails.
    """
    return takedown_service.get_overdue_takedown_notices()


@router.post("/{notice_id}/status")
def update_takedown_sla_status_endpoint(
    notice_id: str,
    payload: Dict[str, Any],
):
    """
    Update takedown notice lifecycle status (DISPATCHED, ACKNOWLEDGED, RESOLVED,
    SLA_BREACHED, ESCALATED) and auto-draft escalation email if breached.
    """
    return takedown_service.update_takedown_sla_status(
        notice_id=notice_id,
        status=str(payload.get("status", "ESCALATED")),
        escalation_level=payload.get("escalation_level"),
        domain=payload.get("domain"),
    )


@router.post("/evidence-package")
def create_takedown_evidence_package(payload: Dict[str, Any]):
    """Bundle WHOIS/DNS snapshots, phishing URLs, and abuse contacts with a SHA-256 digest."""
    try:
        return build_takedown_evidence_package(
            request_id=str(payload.get("request_id") or ""),
            domain=str(payload.get("domain") or ""),
            phishing_urls=payload.get("phishing_urls") or [],
            whois_snapshot=payload.get("whois_snapshot"),
            dns_records=payload.get("dns_records"),
            abuse_contacts=payload.get("abuse_contacts"),
            evidence_refs=payload.get("evidence_refs"),
            sla_hours=float(payload.get("sla_hours", 24.0)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/sla-evaluate")
def evaluate_takedown_sla_endpoint(payload: Dict[str, Any]):
    """Evaluate takedown requests against registrar SLA deadlines and mark overdue ones `escalated`."""
    try:
        return evaluate_takedown_sla(
            requests=payload.get("requests") or [],
            default_sla_hours=float(payload.get("default_sla_hours", 24.0)),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


