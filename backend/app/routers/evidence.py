
"""
FastAPI router for the digital evidence vault and secure upload links.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.models import (
    CustodialActionRequest,
    EvidenceIngestRequest,
    EvidenceItem,
    ForensicExportBundle,
    LegalHoldToggleRequest,
    CreateUploadLinkRequest,
    RevokeUploadLinkRequest,
    UploadEvidenceViaLinkRequest,
    SecureUploadLink,
    UploadLinkValidationResponse,
)
from app.security import (
    Principal,
    get_current_principal,
    require_incident_scope,
    require_roles,
    require_region_access,
)
from app.services import incidents, incident_notifications
from app.services import evidence as evidence_service
from app.services import evidence_upload_link as upload_link_service
from app.services import evidence_access_grants as grant_service
from app.services import audit
import time

router = APIRouter(prefix="/api/evidence", tags=["Digital Evidence Vault & Custody"])

def _lookup_incident(incident_id: str) -> Optional[dict]:
    incident = incidents._get_incident(incident_id)
    if incident is not None:
        return incident
    with incidents._lock:
        return incidents._incidents.get(incident_id)


def _require_evidence_access(evidence: dict, principal: Principal) -> None:
    incident_id = evidence.get("incident_id")
    if not incident_id:
        raise HTTPException(status_code=403, detail="Evidence is not linked to an authorized incident")

    incident = _lookup_incident(incident_id)

    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    require_region_access(incident.get("region", ""), principal)
    require_incident_scope(principal, incident)


def _get_authorized_evidence(evidence_id: str, principal: Principal) -> dict:
    item = evidence_service.get_evidence(evidence_id)
    if not item:
        raise HTTPException(status_code=404, detail="Evidence not found")
    _require_evidence_access(item, principal)
    return item


def _require_case_access(case_id: str, principal: Principal) -> list[dict]:
    if not case_id:
        raise HTTPException(status_code=400, detail="Case ID is required")

    items = evidence_service.list_evidence(case_id=case_id)
    if not items:
        raise HTTPException(status_code=404, detail="Case evidence not found")

    for item in items:
        _require_evidence_access(item, principal)

    return items


def _upload_link_incident_id(link) -> Optional[str]:
    if isinstance(link, dict):
        return link.get("incident_id") or link.get("report_id")
    return getattr(link, "incident_id", None) or getattr(link, "report_id", None)


@router.get("/items", response_model=list[EvidenceItem])
def list_evidence(
    case_id: Optional[str] = None,
    category: Optional[str] = None,
    legal_hold: Optional[bool] = None,
    principal: Principal = Depends(get_current_principal),
):
    items = evidence_service.list_evidence(
        case_id=case_id if isinstance(case_id, str) else None,
        category=category if isinstance(category, str) else None,
        legal_hold=legal_hold if isinstance(legal_hold, bool) else None,
    )
    allowed = []
    for item in items:
        try:
            _require_evidence_access(item, principal)
            allowed.append(item)
        except HTTPException:
            continue
    return allowed



def _grant_actor(principal: Principal) -> str:
    return principal.subject or principal.officer_id or ""


def _validate_grant(grant_id: str, item: dict, principal: Principal, permission: str):
    case_id = item.get("case_id")
    if not case_id:
        raise HTTPException(status_code=403, detail="Evidence is not linked to a case")
    grant, error = grant_service.validate(
        grant_id=grant_id,
        case_id=case_id,
        recipient_id=_grant_actor(principal),
        permission=permission,
    )
    if error:
        if error == "expired":
            audit.record_event(
                actor_id=_grant_actor(principal),
                actor_role=principal.role,
                action="EVIDENCE_GRANT_EXPIRED",
                resource_type="evidence_access_grant",
                resource_id=grant_id,
                metadata={"case_id": case_id},
            )
        audit.record_event(
            actor_id=_grant_actor(principal),
            actor_role=principal.role,
            action="EVIDENCE_GRANT_ACCESS_DENIED",
            resource_type="evidence_access_grant",
            resource_id=grant_id,
            outcome="denied",
            metadata={"case_id": case_id, "permission": permission, "reason": error},
        )
        raise HTTPException(status_code=403, detail="Evidence access grant is invalid or insufficient")
    audit.record_event(
        actor_id=_grant_actor(principal),
        actor_role=principal.role,
        action="EVIDENCE_GRANT_USED",
        resource_type="evidence_access_grant",
        resource_id=grant_id,
        metadata={"case_id": case_id, "evidence_id": item.get("id"), "permission": permission},
    )
    return grant


@router.post("/cases/{case_id}/access-grants", status_code=201)
def create_evidence_access_grant(
    case_id: str,
    payload: dict,
    principal: Principal = Depends(get_current_principal),
):
    if principal.role.lower() not in {"admin", "supervisor", "commander", "command_officer"}:
        raise HTTPException(status_code=403, detail="Insufficient role to create access grants")
    _require_case_access(case_id, principal)
    recipient_id = str(payload.get("recipient_id", "")).strip()
    if not recipient_id:
        raise HTTPException(status_code=400, detail="recipient_id is required")
    try:
        grant = grant_service.create(
            case_id=case_id,
            recipient_id=recipient_id,
            created_by=_grant_actor(principal),
            expires_at=int(payload.get("expires_at", 0)),
            can_read=bool(payload.get("can_read", False)),
            can_download=bool(payload.get("can_download", False)),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    audit.record_event(
        actor_id=_grant_actor(principal),
        actor_role=principal.role,
        action="EVIDENCE_GRANT_CREATED",
        resource_type="evidence_access_grant",
        resource_id=grant["grant_id"],
        metadata={"case_id": case_id, "recipient_id": recipient_id,
                  "expires_at": grant["expires_at"], "can_read": grant["can_read"],
                  "can_download": grant["can_download"]},
    )
    return grant


@router.post("/access-grants/{grant_id}/revoke")
def revoke_evidence_access_grant(
    grant_id: str,
    principal: Principal = Depends(get_current_principal),
):
    if principal.role.lower() not in {"admin", "supervisor", "commander", "command_officer"}:
        raise HTTPException(status_code=403, detail="Insufficient role to revoke access grants")
    grant = grant_service.get(grant_id)
    if not grant:
        raise HTTPException(status_code=404, detail="Access grant not found")
    _require_case_access(grant["case_id"], principal)
    if not grant_service.revoke(grant_id, _grant_actor(principal)):
        raise HTTPException(status_code=409, detail="Access grant has already been revoked")
    audit.record_event(
        actor_id=_grant_actor(principal),
        actor_role=principal.role,
        action="EVIDENCE_GRANT_REVOKED",
        resource_type="evidence_access_grant",
        resource_id=grant_id,
        metadata={"case_id": grant["case_id"]},
    )
    return {"grant_id": grant_id, "revoked": True}


@router.get("/items/{evidence_id}")
def get_evidence(
    evidence_id: str,
    log_view: bool = False,
    grant_id: Optional[str] = None,
    principal: Principal = Depends(get_current_principal),
):
    item = evidence_service.get_evidence(evidence_id)
    if not item:
        raise HTTPException(status_code=404, detail="Evidence not found")
    if grant_id:
        _validate_grant(grant_id, item, principal, "read")
    else:
        _require_evidence_access(item, principal)
    if log_view:
        evidence_service.log_custodial_action(
            evidence_id=evidence_id,
            action="VIEW",
            officer_badge_id=principal.officer_id,
            officer_name=principal.officer_id,
            details="Secure digital viewing session initiated.",
        )
    return item


@router.get("/items/{evidence_id}/content")
def get_evidence_content_bytes(
    evidence_id: str,
    log_download: bool = False,
    grant_id: Optional[str] = None,
    principal: Principal = Depends(get_current_principal),
):
    item = evidence_service.get_evidence(evidence_id)
    if not item:
        raise HTTPException(status_code=404, detail="Evidence not found")
    if grant_id:
        _validate_grant(grant_id, item, principal, "download")
    else:
        _require_evidence_access(item, principal)
    try:
        raw_bytes = evidence_service.get_evidence_bytes(evidence_id, verify_digest=True)
    except evidence_service.EvidenceBlobMissingError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except evidence_service.EvidenceBlobCorruptedError as exc:
        raise HTTPException(
            status_code=500,
            detail="Stored evidence blob failed SHA-256 integrity verification",
        ) from exc
    except evidence_service.EvidenceStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail="Evidence storage is temporarily unavailable",
        ) from exc

    if raw_bytes is None:
        raise HTTPException(status_code=404, detail="Evidence not found")

    evidence_service.log_custodial_action(
        evidence_id=evidence_id,
        action="DOWNLOAD",
        officer_badge_id=principal.officer_id,
        officer_name=principal.officer_id,
        details="Verified evidence bytes retrieved.",
    )

    return Response(
        content=raw_bytes,
        media_type=item.get("mime_type") or "application/octet-stream",
        headers={"X-Content-SHA256": item["sha256_hash"]},
    )


@router.post("/ingest", response_model=EvidenceItem, status_code=201)
def ingest_evidence(
    payload: EvidenceIngestRequest,
    principal: Principal = Depends(get_current_principal),
):
    data = payload.model_dump()
    incident_id = data.get("incident_id")
    if not incident_id:
        raise HTTPException(status_code=400, detail="Evidence must be linked to an incident")

    incident = _lookup_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    require_region_access(incident.get("region", ""), principal)
    data["ingested_by"] = principal.officer_id
    data["officer_badge_id"] = principal.officer_id
    try:
        return evidence_service.ingest_evidence(data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except evidence_service.EvidenceStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail="Evidence storage failed during ingestion",
        ) from exc


@router.get("/items/{evidence_id}/custody-ledger")
def get_custodial_ledger(
    evidence_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _get_authorized_evidence(evidence_id, principal)
    return evidence_service.get_custodial_ledger(evidence_id)


@router.post("/items/{evidence_id}/log-action")
def log_action(
    evidence_id: str,
    payload: CustodialActionRequest,
    principal: Principal = Depends(get_current_principal),
):
    _get_authorized_evidence(evidence_id, principal)
    entry = evidence_service.log_custodial_action(
        evidence_id=evidence_id,
        action=payload.action,
        officer_badge_id=principal.officer_id,
        officer_name=principal.officer_id,
        details=payload.details,
    )
    if not entry:
        raise HTTPException(status_code=404, detail="Evidence not found")
    return entry


@router.post("/items/{evidence_id}/legal-hold")
def toggle_legal_hold(
    evidence_id: str,
    payload: LegalHoldToggleRequest,
    principal: Principal = Depends(require_roles("supervisor", "commander")),
):
    _get_authorized_evidence(evidence_id, principal)
    item = evidence_service.toggle_legal_hold(
        evidence_id=evidence_id,
        legal_hold=payload.legal_hold,
        reason=payload.reason,
        officer_badge_id=principal.officer_id,
        officer_name=principal.officer_id,
    )
    if not item:
        raise HTTPException(status_code=404, detail="Evidence not found")
    return item


@router.post("/items/{evidence_id}/verify")
def verify_integrity(
    evidence_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _get_authorized_evidence(evidence_id, principal)
    result = evidence_service.verify_evidence_integrity(evidence_id)
    evidence_service.log_custodial_action(
        evidence_id=evidence_id,
        action="INTEGRITY_VERIFICATION",
        officer_badge_id=principal.officer_id,
        officer_name=principal.officer_id,
        details=(
            "Evidence integrity verification completed: "
            + ("passed." if result.get("verified") else "failed.")
        ),
    )
    if not result.get("verified") and result.get("error"):
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@router.get("/items/{evidence_id}/verification-history")
def get_verification_history(evidence_id: str):
    """Return previous integrity verification results for an evidence item."""
    item = evidence_service.get_evidence(evidence_id)
    if not item:
        raise HTTPException(status_code=404, detail="Evidence item not found")
    return evidence_service.get_evidence_verification_history(evidence_id)


@router.post("/cases/{case_id}/revalidate")
def revalidate_case_evidence(
    case_id: str,
    initiated_by: str = Query("OFF-ADMIN", description="Authorizing officer"),
):
    """Manually revalidate all evidence associated with a case."""
    if not evidence_service.list_evidence(case_id=case_id):
        raise HTTPException(
            status_code=404,
            detail="No evidence found for this case",
        )

    return evidence_service.revalidate_case_evidence(
        case_id=case_id,
        initiated_by=initiated_by,
        trigger="admin",
    )


@router.get("/forensic-bundle", response_model=ForensicExportBundle)
def generate_forensic_bundle(
    case_id: str = Query(...),
    principal: Principal = Depends(require_roles("supervisor", "commander")),
):
    _require_case_access(case_id, principal)
    bundle = evidence_service.generate_forensic_export_bundle(
        case_id=case_id,
        generated_by=principal.officer_id,
        officer_name=principal.officer_id,
    )
    if not bundle:
        raise HTTPException(status_code=404, detail="Could not generate forensic bundle")
    return bundle


@router.get("/retention-policies")
def list_retention_policies(
    principal: Principal = Depends(get_current_principal),
):
    return evidence_service.list_retention_policies()


@router.post("/upload-links", response_model=SecureUploadLink, status_code=201)
def create_upload_link(
    payload: CreateUploadLinkRequest,
    principal: Principal = Depends(require_roles("supervisor", "commander")),
):
    data = payload.model_dump()
    incident_id = data.get("incident_id") or data.get("report_id")
    if not incident_id:
        raise HTTPException(status_code=400, detail="Upload link must reference an incident")
    incident = _lookup_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_region_access(incident.get("region", ""), principal)
    data["created_by_badge"] = principal.officer_id
    data["officer_name"] = principal.officer_id
    return upload_link_service.create_upload_link(data)


@router.get("/upload-links", response_model=list[SecureUploadLink])
def list_upload_links(
    report_id: Optional[str] = None,
    status: Optional[str] = None,
    principal: Principal = Depends(get_current_principal),
):
    links = upload_link_service.list_upload_links(
        report_id=report_id if isinstance(report_id, str) else None,
        status=status if isinstance(status, str) else None,
    )
    allowed = []
    for link in links:
        incident_id = _upload_link_incident_id(link)
        if not incident_id:
            continue
        incident = _lookup_incident(incident_id)
        if incident:
            try:
                require_region_access(incident.get("region", ""), principal)
                allowed.append(link)
            except HTTPException:
                pass
    return allowed


@router.get("/upload-links/{link_id}", response_model=SecureUploadLink)
def get_upload_link(
    link_id: str,
    principal: Principal = Depends(get_current_principal),
):
    link = upload_link_service.get_upload_link(link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Upload link not found")
    incident_id = _upload_link_incident_id(link)
    if not incident_id:
        raise HTTPException(status_code=403, detail="Upload link has no incident")
    incident = _lookup_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_region_access(incident.get("region", ""), principal)
    return link


@router.post("/upload-links/{link_id}/revoke", response_model=SecureUploadLink)
def revoke_upload_link(
    link_id: str,
    payload: RevokeUploadLinkRequest,
    principal: Principal = Depends(require_roles("supervisor", "commander")),
):
    link = upload_link_service.get_upload_link(link_id)
    if not link:
        raise HTTPException(status_code=404, detail="Upload link not found")
    incident_id = _upload_link_incident_id(link)
    if not incident_id:
        raise HTTPException(status_code=403, detail="Upload link has no incident")
    incident = _lookup_incident(incident_id)
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_region_access(incident.get("region", ""), principal)
    return upload_link_service.revoke_upload_link(
        link_id=link_id,
        revoked_by_badge=principal.officer_id,
        officer_name=principal.officer_id,
        revocation_reason=payload.revocation_reason,
    )


@router.get("/upload/validate", response_model=UploadLinkValidationResponse)
def validate_upload_token(token: str, passcode: Optional[str] = None):
    return upload_link_service.validate_upload_token(
        token=token,
        passcode=passcode if isinstance(passcode, str) else None,
    )


@router.post("/upload/fulfill")
def fulfill_evidence_upload(payload: UploadEvidenceViaLinkRequest):
    try:
        return upload_link_service.upload_evidence_via_link(
            token=payload.token,
            upload_data=payload.model_dump(),
        )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard

        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---------- Evidence Integrity Dashboard API (Issue #726) ----------

import csv as _csv
import io as _io
from fastapi.responses import StreamingResponse as _StreamingResponse
from app.services import audit as _evidence_audit


@router.get("/integrity-dashboard")
def integrity_dashboard():
    results = evidence_service.get_integrity_dashboard()

    _evidence_audit.record_event(
        actor_id="SYSTEM",
        actor_role="system",
        action="EVIDENCE_INTEGRITY_DASHBOARD_VERIFIED",
        resource_type="evidence",
        metadata={"items_checked": len(results)},
    )

    return {
        "total": len(results),
        "verified": sum(r["status"] == "VERIFIED" for r in results),
        "modified": sum(r["status"] == "MODIFIED" for r in results),
        "missing": sum(r["status"] == "MISSING" for r in results),
        "results": results,
    }


@router.get("/integrity-dashboard/history")
def integrity_verification_history():
    return {"history": evidence_service.get_verification_history()}


@router.get("/integrity-dashboard/export")
def export_integrity_dashboard():
    results = evidence_service.get_integrity_dashboard()

    output = _io.StringIO()
    writer = _csv.DictWriter(
        output,
        fieldnames=[
            "evidence_id",
            "status",
            "verified",
            "verified_at",
            "stored_sha256",
            "calculated_sha256",
        ],
    )
    writer.writeheader()
    writer.writerows(results)

    _evidence_audit.record_event(
        actor_id="SYSTEM",
        actor_role="system",
        action="EVIDENCE_INTEGRITY_REPORT_EXPORTED",
        resource_type="evidence",
        metadata={"items_exported": len(results)},
    )

    output.seek(0)
    return _StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=evidence-integrity.csv"
        },
    )

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except evidence_service.EvidenceStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail="Evidence storage failed during upload fulfillment",
        ) from exc


@router.post("/{evidence_id}/verify-tsa")
def verify_tsa_certificate_endpoint(
    evidence_id: str,
    principal: Principal = Depends(get_current_principal),
):
    """
    Verify the RFC 3161 Hardware TSA certificate chain, root authority,
    serial number, and timestamp validity status for an evidence item.
    """
    _get_authorized_evidence(evidence_id, principal)
    try:
        return evidence_service.verify_tsa_certificate_chain(evidence_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{evidence_id}/bind-tsa")
def bind_tsa_timestamp_endpoint(
    evidence_id: str,
    principal: Principal = Depends(require_roles("supervisor", "commander")),
):
    """
    Bind external RFC 3161 Hardware TSA timestamp upon network uplink restoration,
    upgrading any offline Ed25519-stamped token.
    """
    _get_authorized_evidence(evidence_id, principal)
    try:
        return evidence_service.bind_pending_tsa_timestamp(evidence_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/cases/{case_id}/verify-integrity")
def verify_case_integrity_endpoint(
    case_id: str,
    principal: Principal = Depends(get_current_principal),
):
    """
    Recompute and validate every exhibit's SHA-256 hash against the immutable audit chain.
    """
    _require_case_access(case_id, principal)
    return evidence_service.verify_case_evidence_integrity(case_id)


@router.get("/cases/{case_id}/court-bundle")
def download_case_court_bundle_endpoint(
    case_id: str,
    principal: Principal = Depends(get_current_principal),
):
    """
    Assemble exhibits, JSON manifest, custody log, and Section 63 BSA certificate
    into a downloadable ZIP archive.
    """
    _require_case_access(case_id, principal)
    zip_bytes = evidence_service.build_case_court_bundle_zip(case_id)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="Court_Bundle_{case_id}.zip"',
        },
    )


