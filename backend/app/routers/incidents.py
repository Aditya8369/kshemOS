 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard

from fastapi import APIRouter, HTTPException



from app.models import (

    Incident,

    IncidentCreateRequest,

    IncidentFeedResponse,

    IncidentUpdateRequest,

    RegionStaffing,

    StaffingUpdateRequest,

    SyncBatchRequest,

    SyncBatchResponse,

)

from app.services import incidents



router = APIRouter(prefix="/api/incidents", tags=["Operational Incident Dashboard"])





@router.get("", response_model=IncidentFeedResponse)

def feed():

    return incidents.get_feed()





@router.post("", response_model=Incident, status_code=201)

def create(payload: IncidentCreateRequest):

    return incidents.create_incident(**payload.model_dump())





@router.patch("/{incident_id}", response_model=Incident)

def update(incident_id: str, payload: IncidentUpdateRequest):

    # Only fields the client actually sent are applied, so `null` is never

    # mistaken for "clear this field" — clients send "" to clear instead.

    changes = payload.model_dump(exclude_unset=True, exclude_none=True)

    expected_version = payload.expected_version

    force = payload.force or False

    result = incidents.update_incident(

        incident_id,

        changes,

        expected_version=expected_version,

        force=force,

    )

    if result is None:

        raise HTTPException(status_code=404, detail="Incident not found")

    if isinstance(result, dict) and result.get("conflict"):

        raise HTTPException(

            status_code=409,

            detail={

                "message": "Conflict detected: incident was modified on server",

                "conflict": True,

                "server_incident": result["server_incident"],

                "expected_version": result["expected_version"],

                "current_version": result["current_version"],

                "conflicting_fields": result["conflicting_fields"],

            },

        )

    return result





@router.post("/sync", response_model=SyncBatchResponse)

def sync_batch(payload: SyncBatchRequest):

    """Mobile offline sync endpoint for field units.



    Applies queued status updates, incident logs, and new reports created while

    offline. Evaluates concurrency versions to detect conflicts with HQ updates.

    """

    return incidents.sync_queue_items([item.model_dump() for item in payload.items])





@router.put("/staffing/{region}", response_model=RegionStaffing)

def update_staffing(region: str, payload: StaffingUpdateRequest):

    if not incidents.set_staffing(region, payload.officers_on_duty):

        raise HTTPException(status_code=404, detail="Unknown region")

    return {"region": region, "officers_on_duty": payload.officers_on_duty}



# ---------- Incident Resolution Quality Review API ----------


 feat/727-privacy-request-management


from fastapi import APIRouter, HTTPException
from app.models import (
    Incident,
    IncidentCreateRequest,
    IncidentFeedResponse,
    IncidentUpdateRequest,
    RegionStaffing,
    StaffingUpdateRequest,
    SyncBatchRequest,
    SyncBatchResponse,
)
from app.services import incidents
router = APIRouter(prefix="/api/incidents", tags=["Operational Incident Dashboard"])
@router.get("", response_model=IncidentFeedResponse)
def feed():
    return incidents.get_feed()
@router.post("", response_model=Incident, status_code=201)
def create(payload: IncidentCreateRequest):
    return incidents.create_incident(**payload.model_dump())
@router.patch("/{incident_id}", response_model=Incident)
def update(incident_id: str, payload: IncidentUpdateRequest):
    # Only fields the client actually sent are applied, so `null` is never
    # mistaken for "clear this field" — clients send "" to clear instead.
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    expected_version = payload.expected_version
    force = payload.force or False
    result = incidents.update_incident(
        incident_id,
        changes,
        expected_version=expected_version,
        force=force,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if isinstance(result, dict) and result.get("conflict"):
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Conflict detected: incident was modified on server",
                "conflict": True,
                "server_incident": result["server_incident"],
                "expected_version": result["expected_version"],
                "current_version": result["current_version"],
                "conflicting_fields": result["conflicting_fields"],
            },
        )
    return result
@router.post("/sync", response_model=SyncBatchResponse)
def sync_batch(payload: SyncBatchRequest):
    """Mobile offline sync endpoint for field units.
    Applies queued status updates, incident logs, and new reports created while
    offline. Evaluates concurrency versions to detect conflicts with HQ updates.
    """
    return incidents.sync_queue_items([item.model_dump() for item in payload.items])
@router.put("/staffing/{region}", response_model=RegionStaffing)
def update_staffing(region: str, payload: StaffingUpdateRequest):
    if not incidents.set_staffing(region, payload.officers_on_duty):
        raise HTTPException(status_code=404, detail="Unknown region")
    return {"region": region, "officers_on_duty": payload.officers_on_duty}
# ---------- Incident Resolution Quality Review API ----------


from datetime import datetime, timezone

import json as _review_json
import os as _review_os
import secrets as _review_secrets
 feat/727-privacy-request-management

 feat/727-privacy-request-management

from fastapi import APIRouter, Body as _HandoverBody, Depends, HTTPException, Query


from fastapi import APIRouter, HTTPException
from app.models import (
    Incident,
    IncidentCreateRequest,
    IncidentFeedResponse,
    IncidentUpdateRequest,
    RegionStaffing,
    StaffingUpdateRequest,
    SyncBatchRequest,
    SyncBatchResponse,
)
from app.services import incidents
router = APIRouter(prefix="/api/incidents", tags=["Operational Incident Dashboard"])
@router.get("", response_model=IncidentFeedResponse)
def feed():
    return incidents.get_feed()
@router.post("", response_model=Incident, status_code=201)
def create(payload: IncidentCreateRequest):
    return incidents.create_incident(**payload.model_dump())
@router.patch("/{incident_id}", response_model=Incident)
def update(incident_id: str, payload: IncidentUpdateRequest):
    # Only fields the client actually sent are applied, so `null` is never
    # mistaken for "clear this field" — clients send "" to clear instead.
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    expected_version = payload.expected_version
    force = payload.force or False
    result = incidents.update_incident(
        incident_id,
        changes,
        expected_version=expected_version,
        force=force,
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    if isinstance(result, dict) and result.get("conflict"):
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Conflict detected: incident was modified on server",
                "conflict": True,
                "server_incident": result["server_incident"],
                "expected_version": result["expected_version"],
                "current_version": result["current_version"],
                "conflicting_fields": result["conflicting_fields"],
            },
        )
    return result
@router.post("/sync", response_model=SyncBatchResponse)
def sync_batch(payload: SyncBatchRequest):
    """Mobile offline sync endpoint for field units.
    Applies queued status updates, incident logs, and new reports created while
    offline. Evaluates concurrency versions to detect conflicts with HQ updates.
    """
    return incidents.sync_queue_items([item.model_dump() for item in payload.items])
@router.put("/staffing/{region}", response_model=RegionStaffing)
def update_staffing(region: str, payload: StaffingUpdateRequest):
    if not incidents.set_staffing(region, payload.officers_on_duty):
        raise HTTPException(status_code=404, detail="Unknown region")
    return {"region": region, "officers_on_duty": payload.officers_on_duty}
# ---------- Incident Resolution Quality Review API ----------
from datetime import datetime, timezone
import json as _review_json
import os as _review_os
import secrets as _review_secrets
from fastapi import APIRouter, Body as _HandoverBody, Depends, HTTPException, Query


 feat/726-evidence-integrity-dashboard

 feat/726-evidence-integrity-dashboard


from fastapi import APIRouter, Body as _HandoverBody, Depends, HTTPException, Query


from fastapi import Depends as _ReviewDepends
from fastapi import HTTPException as _ReviewHTTPException
from fastapi import status as _ReviewStatus
from fastapi.security import HTTPAuthorizationCredentials as _ReviewCredentials
from fastapi.security import HTTPBearer as _ReviewHTTPBearer
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
feat/726-evidence-integrity-dashboard


from app.models import ResolutionReviewRequest
from app.services import audit as incident_review_audit

_incident_reviewer_bearer = _ReviewHTTPBearer(auto_error=False)



from app.models import ResolutionReviewRequest
from app.services import audit as incident_review_audit
_incident_reviewer_bearer = _ReviewHTTPBearer(auto_error=False)

def require_incident_reviewer(
    credentials: _ReviewCredentials | None = _ReviewDepends(_incident_reviewer_bearer),
) -> str:
    if credentials is None:
        raise _ReviewHTTPException(
            status_code=_ReviewStatus.HTTP_401_UNAUTHORIZED,
            detail="Reviewer authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    raw_mapping = _review_os.getenv("INCIDENT_REVIEWER_TOKENS", "")


    raw_mapping = _review_os.getenv("INCIDENT_REVIEWER_TOKENS", "")

    try:
        configured_tokens = _review_json.loads(raw_mapping)
    except (ValueError, TypeError):
        configured_tokens = None
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    if not isinstance(configured_tokens, dict):
        raise _ReviewHTTPException(
            status_code=_ReviewStatus.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reviewer authentication is not configured",
        )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

    supplied_token = credentials.credentials
    matched_reviewer = None


 feat/726-evidence-integrity-dashboard


    supplied_token = credentials.credentials
    matched_reviewer = None

 feat/727-privacy-request-management


    supplied_token = credentials.credentials
    matched_reviewer = None


    for token, reviewer_id in configured_tokens.items():
        if (
            isinstance(token, str)
            and len(token) >= 32
            and isinstance(reviewer_id, str)
            and reviewer_id.strip()
            and _review_secrets.compare_digest(
                supplied_token.encode("utf-8"),
                token.encode("utf-8"),
            )
        ):
            matched_reviewer = reviewer_id.strip()
 feat/727-privacy-request-management
 feat/727-privacy-request-management

feat/726-evidence-integrity-dashboard



    if matched_reviewer is None:
        raise _ReviewHTTPException(
            status_code=_ReviewStatus.HTTP_401_UNAUTHORIZED,
            detail="Invalid reviewer credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
 feat/727-privacy-request-management
feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    return matched_reviewer



    return matched_reviewer

@router.post(
    "/{incident_id}/resolution-reviews",
    status_code=201,
)
def submit_incident_resolution_review(
    incident_id: str,
    request: ResolutionReviewRequest,
    reviewer_id: str = _ReviewDepends(require_incident_reviewer),
):
    try:
        review = incidents.submit_resolution_review(
            incident_id,
            reviewer_id=reviewer_id,
            decision=request.decision,
            documentation_rating=request.documentation_rating,
            feedback=request.feedback,
        )
    except ValueError as exc:
        raise _ReviewHTTPException(
            status_code=_ReviewStatus.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
 feat/727-privacy-request-management
feat/727-privacy-request-management

feat/726-evidence-integrity-dashboard



    if review is None:
        raise _ReviewHTTPException(
            status_code=_ReviewStatus.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    incident_review_audit.record_event(
        actor_id=reviewer_id,
        actor_role="reviewer",
        action="INCIDENT_RESOLUTION_REVIEWED",
        resource_type="incident",
        resource_id=incident_id,
        metadata={
            "review_id": review["review_id"],
            "decision": review["decision"],
            "documentation_rating": review["documentation_rating"],
        },
    )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    return review


 feat/727-privacy-request-management

    return review

@router.get("/resolution-reviews/incomplete")
def list_incomplete_resolution_reviews(
    reviewer_id: str = _ReviewDepends(require_incident_reviewer),
):
    return incidents.get_incomplete_resolution_reviews()
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard




@router.get("/resolution-reviews/statistics")
def resolution_review_statistics(
    reviewer_id: str = _ReviewDepends(require_incident_reviewer),
):
    return incidents.get_resolution_review_statistics()
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard




# ---------- Analyst Shift Handover API ----------

from fastapi import Body as _HandoverBody
from app.routers.graph import require_graph_analyst as require_handover_analyst
from app.services import audit as handover_audit



# ---------- Analyst Shift Handover API ----------
from fastapi import Body as _HandoverBody
from app.routers.graph import require_graph_analyst as require_handover_analyst
from app.services import audit as handover_audit

@router.post("/shift-handovers", status_code=201)
def create_analyst_shift_handover(
    payload: dict = _HandoverBody(...),
    analyst_id: str = Depends(require_handover_analyst),
):
    outgoing = str(payload.get("outgoing_analyst", "")).strip()
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    if outgoing != analyst_id:
        raise HTTPException(
            status_code=403,
            detail="Only the authenticated outgoing analyst can initiate this handover",
        )
 feat/727-privacy-request-management
feat/727-privacy-request-management

feat/726-evidence-integrity-dashboard



    try:
        handover = incidents.create_shift_handover(
            outgoing_analyst=outgoing,
            incoming_analyst=str(payload.get("incoming_analyst", "")),
            summary=str(payload.get("summary", "")),
            outstanding_actions=payload.get("outstanding_actions", []),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    handover_audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="ANALYST_SHIFT_HANDOVER_CREATED",
        resource_type="incident_handover",
        resource_id=handover["handover_id"],
        metadata={
            "incoming_analyst": handover["incoming_analyst"],
            "transferred_count": len(handover["transferred_incident_ids"]),
        },
    )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    return handover


 feat/727-privacy-request-management


    return handover

@router.post("/shift-handovers/{handover_id}/acknowledge")
def acknowledge_analyst_shift_handover(
    handover_id: str,
    analyst_id: str = Depends(require_handover_analyst),
):
    try:
        handover = incidents.acknowledge_shift_handover(
            handover_id,
            analyst_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found")


    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found")

    handover_audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="ANALYST_SHIFT_HANDOVER_ACKNOWLEDGED",
        resource_type="incident_handover",
        resource_id=handover_id,
    )
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    return handover



    return handover

@router.get("/shift-handovers")
def list_analyst_shift_handovers(
    analyst_id: str = Depends(require_handover_analyst),
):
    return incidents.get_shift_handovers(analyst_id)
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



from fastapi import Depends

# ---------- Analyst Collaboration Notes API (Issue #725) ----------

from app.routers.graph import require_graph_analyst as require_note_analyst
from app.services import audit as note_audit
from fastapi import Body as _NoteBody


@router.post("/{incident_id}/collaboration-notes")
def create_incident_collaboration_note(
    incident_id: str,
    payload: dict = _NoteBody(...),
    analyst_id: str = Depends(require_note_analyst),
):
    try:
        note = incidents.create_collaboration_note(
            incident_id,
            analyst_id,
            str(payload.get("content", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if note is None:
        raise HTTPException(status_code=404, detail="Incident not found")

    note_audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="INCIDENT_COLLABORATION_NOTE_CREATED",
        resource_type="incident",
        resource_id=incident_id,
        metadata={
            "note_id": note["note_id"],
            "mention_count": len(note["mentions"]),
        },
    )
    return note


@router.get("/{incident_id}/collaboration-notes")
def list_incident_collaboration_notes(
    incident_id: str,
    analyst_id: str = Depends(require_note_analyst),
):
    notes = incidents.get_collaboration_notes(incident_id)
    if notes is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return {"notes": notes}


@router.patch("/collaboration-notes/{note_id}")
def edit_incident_collaboration_note(
    note_id: str,
    payload: dict = _NoteBody(...),
    analyst_id: str = Depends(require_note_analyst),
):
    try:
        note = incidents.update_collaboration_note(
            note_id,
            analyst_id,
            str(payload.get("content", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    if note is None:
        raise HTTPException(status_code=404, detail="Note not found")

    note_audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="INCIDENT_COLLABORATION_NOTE_UPDATED",
        resource_type="incident",
        resource_id=note["incident_id"],
        metadata={
            "note_id": note_id,
            "version": note["version"],
        },
    )
    return note

﻿from fastapi import APIRouter, Depends, HTTPException, Query



from fastapi import Depends
﻿from fastapi import APIRouter, Depends, HTTPException, Query

import json
import os
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
 feat/727-privacy-request-management
 feat/727-privacy-request-management




from app.models import (
    AlertLifecycleRequest,
    Incident,
    IncidentCreateRequest,
    IncidentFeedResponse,
    IncidentUpdateRequest,
    InvestigationLifecycleRequest,
    RegionStaffing,
    ResolutionReviewRequest,
    StaffingUpdateRequest,
    SyncBatchRequest,
    SyncBatchResponse,
)
from app.routers.graph import require_graph_analyst as require_handover_analyst
from app.security import (
    Principal,
    get_current_principal,
    has_permission,
    redact_incident,
    require_create_scope,
    require_incident_scope,
    require_region_access,
)
from app.services import (
    audit,
    evidence as evidence_service,
    incident_event_bridge,
    incidents,
    regional_threat_mesh,
)
router = APIRouter(
    prefix="/api/incidents",
    tags=["Operational Incident Dashboard"],
)
bearer_scheme = HTTPBearer(auto_error=False)
_incident_reviewer_bearer = HTTPBearer(auto_error=False)
def require_escalation_approver(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Resolve approver identity from server-configured bearer credentials."""
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Escalation approver authentication is required",
        )
    configured = os.getenv("INCIDENT_ESCALATION_APPROVER_TOKENS", "")
    if not configured:
        raise HTTPException(
            status_code=503,
            detail="Escalation approver authentication is not configured",
        )
    try:
        token_map = json.loads(configured)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=503,
            detail="Invalid approver token configuration",
        ) from exc
    if not isinstance(token_map, dict):
        raise HTTPException(status_code=503, detail="Invalid approver token mapping")
    for token, approver_id in token_map.items():
        if (
            isinstance(token, str)
            and len(token) >= 32
            and isinstance(approver_id, str)
            and approver_id.strip()
            and secrets.compare_digest(
                credentials.credentials.encode(),
                token.encode(),
            )
        ):
            return approver_id.strip()
    raise HTTPException(status_code=401, detail="Invalid approver credentials")
def require_incident_reviewer(
    credentials: HTTPAuthorizationCredentials | None = Depends(_incident_reviewer_bearer),
) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Reviewer authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    raw_mapping = os.getenv("INCIDENT_REVIEWER_TOKENS", "")
    try:
        configured_tokens = json.loads(raw_mapping)
    except (ValueError, TypeError):
        configured_tokens = None
    if not isinstance(configured_tokens, dict):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Reviewer authentication is not configured",
        )
    supplied_token = credentials.credentials
    matched_reviewer = None
    for token, reviewer_id in configured_tokens.items():
        if (
            isinstance(token, str)
            and len(token) >= 32
            and isinstance(reviewer_id, str)
            and reviewer_id.strip()
            and secrets.compare_digest(
                supplied_token.encode("utf-8"),
                token.encode("utf-8"),
            )
        ):
            matched_reviewer = reviewer_id.strip()
    if matched_reviewer is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid reviewer credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return matched_reviewer
def _require_action(principal: Principal, action: str) -> None:
    if not has_permission(principal, "incidents", action):
        raise HTTPException(status_code=403, detail="Access forbidden")
def _incident_for_principal(incident_id: str, principal: Principal) -> dict:
    incident = next(
        (
            item
            for item in incidents.get_feed().get("incidents", [])
            if item.get("id") == incident_id
        ),
        None,
    )
    if incident is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    require_incident_scope(principal, incident)
    return incident
def _validate_create(payload: IncidentCreateRequest, principal: Principal) -> None:
    region = (
        payload.region
        if payload.region in incidents.REGIONS
        else incidents.UNSPECIFIED_REGION
    )
    require_create_scope(principal, region)
def _validate_update(
    changes: dict,
    incident: dict,
    principal: Principal,
    force: bool,
) -> None:
    if force and principal.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Forced version overrides are not permitted",
        )
    if principal.role == "responder":
        if incident.get("assigned_to") != principal.officer_id:
            raise HTTPException(
                status_code=403,
                detail="Responders may update only incidents assigned to them",
            )
        forbidden = set(changes) - {"status"}
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail="Responders may only update incident status",
            )
def _visible_regions(principal: Principal, regions: list[str]) -> list[str]:
    if principal.role == "admin":
        return regions
    visible = []
    for region in regions:
        try:
            require_region_access(region, principal)
        except HTTPException:
            continue
        visible.append(region)
    return visible
@router.post("/{incident_id}/escalation-approvals", status_code=201)
def request_escalation_approval(incident_id: str, payload: dict):
    try:
        result = incidents.create_escalation_approval(
            incident_id,
            str(payload.get("reason", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    return result
@router.post("/escalation-approvals/{request_id}/decision")
def decide_escalation(
    request_id: str,
    payload: dict,
    approver_id: str = Depends(require_escalation_approver),
):
    try:
        result = incidents.decide_escalation_approval(
            request_id,
            approver_id=approver_id,
            decision=str(payload.get("decision", "")),
            reason=str(payload.get("reason", "")),
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return result
@router.get("/escalation-approvals/{request_id}")
def escalation_approval_status(request_id: str):
    result = incidents.get_escalation_approval(request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Approval request not found")
    return result
@router.get("", response_model=IncidentFeedResponse)
def feed(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    status_filter: str | None = Query(None, alias="status"),
    severity: str | None = Query(None),
    category: str | None = Query(None),
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "read")
    result = incidents.get_feed()
    visible_incidents = []
    for incident in result.get("incidents", []):
        try:
            require_incident_scope(principal, incident)
        except HTTPException:
            continue
        visible_incidents.append(redact_incident(incident, principal))
    allowed_sort_fields = {
        "created_at", "updated_at", "severity", "status", "category", "id"
    }
    if sort_by not in allowed_sort_fields:
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported sort_by field. Choose from: {', '.join(sorted(allowed_sort_fields))}",
        )
    if status_filter:
        visible_incidents = [
            item for item in visible_incidents
            if item.get("status") == status_filter
        ]
    if severity:
        visible_incidents = [
            item for item in visible_incidents
            if item.get("severity") == severity
        ]
    if category:
        visible_incidents = [
            item for item in visible_incidents
            if item.get("category") == category
        ]
    visible_incidents.sort(
        key=lambda item: (
            item.get(sort_by) is None,
            str(item.get(sort_by, "")).lower(),
            str(item.get("id", "")),
        ),
        reverse=(sort_order == "desc"),
    )
    total = len(visible_incidents)
    total_pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    visible_incidents = visible_incidents[start:start + page_size]
    visible_regions = set(_visible_regions(principal, result.get("regions", [])))
    result["incidents"] = visible_incidents
    result["pagination"] = {
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
    }
    result["regions"] = [
        region for region in result.get("regions", [])
        if region in visible_regions
    ]
    result["staffing"] = [
        item for item in result.get("staffing", [])
        if item.get("region") in visible_regions
    ]
    return result
@router.post("", response_model=Incident, status_code=201)
def create(
    payload: IncidentCreateRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "create")
    _validate_create(payload, principal)
    data = payload.model_dump()
    operation_id = data.pop("operation_id", None)
    result = incidents.create_incident_idempotent(
        data,
        subject=principal.subject,
        operation_id=operation_id,
    )
    return redact_incident(result["incident"], principal)
@router.get("/archived", response_model=list[Incident])
def archived_investigations(
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "read")
    results = []
    for item in incidents.get_feed().get("incidents", []):
        if item.get("lifecycle_state", "open") != "archived":
            continue
        try:
            require_incident_scope(principal, item)
        except HTTPException:
            continue
        results.append(redact_incident(item, principal))
    return results
@router.get("/search")
def unified_search(
    q: str = Query(..., min_length=1, max_length=200),
    record_type: str = Query("all", pattern="^(all|incidents|evidence|threats)$"),
    start_date: str | None = None,
    end_date: str | None = None,
    principal: Principal = Depends(get_current_principal),
):
    """Search authorized incidents, evidence metadata and published threat intelligence."""
    _require_action(principal, "read")
    term = q.strip().lower()
    if not term:
        raise HTTPException(status_code=422, detail="Search query cannot be empty")
    def matches(item):
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        return term in str(item).lower()
    def in_date_range(item, *date_fields):
        value = next((item.get(field) for field in date_fields if item.get(field)), None)
        if value is None:
            return not start_date and not end_date
        try:
            if isinstance(value, (int, float)):
                date_value = datetime.fromtimestamp(
                    value / 1000 if value > 10_000_000_000 else value,
                    tz=timezone.utc,
                ).date()
            else:
                date_value = datetime.fromisoformat(
                    str(value).replace("Z", "+00:00")
                ).date()
            if start_date and date_value < datetime.fromisoformat(start_date).date():
                return False
            if end_date and date_value > datetime.fromisoformat(end_date).date():
                return False
            return True
        except (ValueError, TypeError, OverflowError):
            return False
    results = {"incidents": [], "evidence": [], "threats": []}
    if record_type in ("all", "incidents"):
        for item in incidents.get_feed().get("incidents", []):
            try:
                require_incident_scope(principal, item)
            except HTTPException:
                continue
            if matches(item) and in_date_range(item, "opened_at", "updated_at"):
                results["incidents"].append({
                    "id": item.get("id"),
                    "type": "incident",
                    "title": item.get("title"),
                    "description": item.get("description"),
                    "url": f"/incidents/{item.get('id')}",
                    "record": redact_incident(item, principal),
                })
    if record_type in ("all", "evidence"):
        for item in evidence_service.list_evidence():
            try:
                incident_id = item.get("incident_id")
                incident = incidents.get_incident(incident_id) if incident_id else None
                if not incident:
                    continue
                require_region_access(incident.get("region", ""), principal)
                require_incident_scope(principal, incident)
            except HTTPException:
                continue
            if matches(item) and in_date_range(item, "ingested_at", "created_at"):
                results["evidence"].append({
                    "id": item.get("id"),
                    "type": "evidence",
                    "title": item.get("filename") or item.get("name") or item.get("id"),
                    "url": f"/evidence/{item.get('id')}",
                    "record": item,
                })
    if record_type in ("all", "threats"):
        # Draft advisories are restricted to administrators and commanders.
        if principal.role in ("admin", "commander"):
            for item in regional_threat_mesh.list_micro_advisories(
                status="PUBLISHED_ACTIVE"
            ):
                data = item.model_dump()
                if matches(data) and in_date_range(data, "drafted_at", "published_at"):
                    results["threats"].append({
                        "id": data.get("id"),
                        "type": "threat",
                        "title": data.get("title") or data.get("scam_type") or data.get("id"),
                        "url": f"/threat-mesh/advisories/{data.get('id')}",
                        "record": data,
                    })
    return {
        "query": q,
        "record_type": record_type,
        "total": sum(len(items) for items in results.values()),
        "results": results,
        "message": (
            "No matching records found. Try different keywords or adjust your filters."
            if not any(results.values()) else None
        ),
    }
# ---------- Incident Resolution Quality Review API ----------
@router.post("/{incident_id}/resolution-reviews", status_code=201)
def submit_incident_resolution_review(
    incident_id: str,
    request: ResolutionReviewRequest,
    reviewer_id: str = Depends(require_incident_reviewer),
):
    try:
        review = incidents.submit_resolution_review(
            incident_id,
            reviewer_id=reviewer_id,
            decision=request.decision,
            documentation_rating=request.documentation_rating,
            feedback=request.feedback,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incident not found",
        )
    audit.record_event(
        actor_id=reviewer_id,
        actor_role="reviewer",
        action="INCIDENT_RESOLUTION_REVIEWED",
        resource_type="incident",
        resource_id=incident_id,
        metadata={
            "review_id": review["review_id"],
            "decision": review["decision"],
            "documentation_rating": review["documentation_rating"],
        },
    )
    return review
@router.get("/resolution-reviews/incomplete")
def list_incomplete_resolution_reviews(
    reviewer_id: str = Depends(require_incident_reviewer),
):
    return incidents.get_incomplete_resolution_reviews()
@router.get("/resolution-reviews/statistics")
def resolution_review_statistics(
    reviewer_id: str = Depends(require_incident_reviewer),
):
    return incidents.get_resolution_review_statistics()
# ---------- Analyst Shift Handover API ----------
@router.post("/shift-handovers", status_code=201)
def create_analyst_shift_handover(
    payload: dict = Body(...),
    analyst_id: str = Depends(require_handover_analyst),
):
    outgoing = str(payload.get("outgoing_analyst", "")).strip()
    if outgoing != analyst_id:
        raise HTTPException(
            status_code=403,
            detail="Only the authenticated outgoing analyst can initiate this handover",
        )
    try:
        handover = incidents.create_shift_handover(
            outgoing_analyst=outgoing,
            incoming_analyst=str(payload.get("incoming_analyst", "")),
            summary=str(payload.get("summary", "")),
            outstanding_actions=payload.get("outstanding_actions", []),
        )
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="ANALYST_SHIFT_HANDOVER_CREATED",
        resource_type="incident_handover",
        resource_id=handover["handover_id"],
        metadata={
            "incoming_analyst": handover["incoming_analyst"],
            "transferred_count": len(handover["transferred_incident_ids"]),
        },
    )
    return handover
@router.post("/shift-handovers/{handover_id}/acknowledge")
def acknowledge_analyst_shift_handover(
    handover_id: str,
    analyst_id: str = Depends(require_handover_analyst),
):
    try:
        handover = incidents.acknowledge_shift_handover(
            handover_id,
            analyst_id,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if handover is None:
        raise HTTPException(status_code=404, detail="Handover not found")
    audit.record_event(
        actor_id=analyst_id,
        actor_role="analyst",
        action="ANALYST_SHIFT_HANDOVER_ACKNOWLEDGED",
        resource_type="incident_handover",
        resource_id=handover_id,
    )
    return handover
@router.get("/shift-handovers")
def list_analyst_shift_handovers(
    analyst_id: str = Depends(require_handover_analyst),
):
    return incidents.get_shift_handovers(analyst_id)
@router.post("/{incident_id}/lifecycle", response_model=Incident)
def update_investigation_lifecycle(
    incident_id: str,
    payload: InvestigationLifecycleRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "update")
    current = _incident_for_principal(incident_id, principal)
    reopening = current.get("lifecycle_state", "open") == "archived"
    if reopening and principal.role != "admin":
        raise HTTPException(status_code=403, detail="Only administrators may reopen archived investigations")
    if reopening and not (payload.reason and payload.reason.strip()):
        raise HTTPException(status_code=422, detail="A reason is required to reopen an archived investigation")
    try:
        updated = incidents.transition_investigation_lifecycle(
            incident_id,
            payload.target_state,
            actor_id=principal.officer_id or principal.subject,
            actor_role=principal.role,
            reason=payload.reason,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    audit.record_event(
        actor_id=principal.officer_id or principal.subject,
        actor_role=principal.role,
        action="INVESTIGATION_LIFECYCLE_CHANGED",
        resource_type="investigation",
        resource_id=incident_id,
        metadata={
            "previous_state": current.get("lifecycle_state", "open"),
            "new_state": payload.target_state,
            "reason": payload.reason,
        },
    )
    return redact_incident(updated, principal)
@router.post("/{incident_id}/alert-lifecycle", response_model=Incident)
def update_alert_lifecycle(
    incident_id: str,
    payload: AlertLifecycleRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "update")
    current = _incident_for_principal(incident_id, principal)
    try:
        updated = incidents.transition_alert_lifecycle(
            incident_id,
            payload.target_state,
            actor_id=principal.officer_id or principal.subject,
            actor_role=principal.role,
            notes=payload.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Incident not found")
    audit.record_event(
        actor_id=principal.officer_id or principal.subject,
        actor_role=principal.role,
        action="ALERT_LIFECYCLE_CHANGED",
        resource_type="incident",
        resource_id=incident_id,
        metadata={
            "previous_state": current.get("alert_lifecycle_state", "new"),
            "new_state": payload.target_state,
            "notes": payload.notes,
        },
    )
    return redact_incident(updated, principal)
@router.get("/{incident_id}/activity")
def incident_activity(
    incident_id: str,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "read")
    _incident_for_principal(incident_id, principal)
    return incident_event_bridge.list_outbox_events(incident_id)
@router.patch("/{incident_id}", response_model=Incident)
def update(
    incident_id: str,
    payload: IncidentUpdateRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "update")
    current = _incident_for_principal(incident_id, principal)
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    operation_id = changes.pop("operation_id", None)
    changes.pop("expected_version", None)
    changes.pop("force", None)
    force = payload.force
    _validate_update(changes, current, principal, force)
    new_assignee = (changes.get("assigned_to") or "").strip()
    old_assignee = (current.get("assigned_to") or "").strip()
    inactive_statuses = {"resolved", "closed", "false_positive"}
    if (
        new_assignee
        and new_assignee != old_assignee
        and current.get("status") not in inactive_statuses
    ):
        workload = incidents.get_analyst_workload()
        analyst = next(
            (item for item in workload["analysts"]
             if item["analyst_id"] == new_assignee),
            None,
        )
        if analyst and analyst["available_capacity"] <= 0:
            raise HTTPException(
                status_code=409,
                detail="Analyst has reached maximum active incident capacity",
            )
    if current.get("lifecycle_state", "open") == "archived":
        raise HTTPException(status_code=409, detail="Archived investigations are read-only")
    result = incidents.update_incident_idempotent_authorized(
        principal,
        incident_id,
        changes,
        subject=principal.subject,
        operation_id=operation_id,
        expected_version=payload.expected_version,
        force=force,
    )
    if result["status"] == "failed":
        raise HTTPException(status_code=404, detail="Incident not found")
    if result["status"] == "conflict":
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Conflict detected: incident was modified on server",
                "conflict": True,
                "operation_id": operation_id,
                "replayed": result.get("replayed", False),
                "server_incident": redact_incident(
                    result["server_incident"], principal
                ),
                "expected_version": result["expected_version"],
                "current_version": result["current_version"],
                "conflicting_fields": result["conflicting_fields"],
            },
        )
    return redact_incident(result["incident"], principal)
@router.post("/sync", response_model=SyncBatchResponse)
def sync_batch(
    payload: SyncBatchRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "sync")
    authorised_items = []
    existing = incidents.get_incidents_by_id({
        item.incident_id
        for item in payload.items
        if item.action == "update" and item.incident_id and item.changes is not None
    })
    for item in payload.items:
        item_data = item.model_dump()
        if item.action == "create":
            if item.create_payload is None:
                raise HTTPException(
                    status_code=400,
                    detail="Sync create item requires create_payload",
                )
            if not has_permission(principal, "incidents", "create"):
                item_data["action"] = "unauthorized"
            else:
                try:
                    _validate_create(item.create_payload, principal)
                except HTTPException:
                    item_data["action"] = "unauthorized"
        elif item.action == "update":
            if not item.incident_id or item.changes is None:
                raise HTTPException(
                    status_code=400,
                    detail="Sync update item requires incident_id and changes",
                )
            current = existing.get(item.incident_id)
            if current is not None:
                try:
                    require_incident_scope(principal, current)
                    changes = item.changes.model_dump(
                        exclude_unset=True,
                        exclude_none=True,
                    )
                    changes.pop("operation_id", None)
                    changes.pop("expected_version", None)
                    changes.pop("force", None)
                    _validate_update(
                        changes,
                        current,
                        principal,
                        item.force or item.changes.force,
                    )
                except HTTPException:
                    item_data["incident_id"] = "UNAUTHORIZED"
        authorised_items.append(item_data)
    response = incidents.sync_queue_items(
        authorised_items,
        subject=principal.subject,
    )
    for result in response["results"]:
        if result.get("incident"):
            result["incident"] = redact_incident(
                result["incident"], principal
            )
        if result.get("server_incident"):
            result["server_incident"] = redact_incident(
                result["server_incident"], principal
            )
    return response
@router.put("/staffing/{region}", response_model=RegionStaffing)
def update_staffing(
    region: str,
    payload: StaffingUpdateRequest,
    principal: Principal = Depends(get_current_principal),
):
    _require_action(principal, "manage_staffing")
    require_region_access(region, principal)
    if not incidents.set_staffing(region, payload.officers_on_duty):
        raise HTTPException(status_code=404, detail="Unknown region")
 feat/727-privacy-request-management
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
feat/726-evidence-integrity-dashboard

    return {"region": region, "officers_on_duty": payload.officers_on_duty}


    return {"region": region, "officers_on_duty": payload.officers_on_duty}

from datetime import datetime, timezone
from fastapi import Query
from app.services import evidence as evidence_service
from app.services import regional_threat_mesh
@router.get("/search")
def unified_search(
    q: str = Query(..., min_length=1, max_length=200),
    record_type: str = Query("all", pattern="^(all|incidents|evidence|threats)$"),
    start_date: str | None = None,
    end_date: str | None = None,
    principal: Principal = Depends(get_current_principal),
):
    """Search authorized incidents, evidence metadata and published threat intelligence."""
    _require_action(principal, "read")
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    term = q.strip().lower()
    if not term:
        raise HTTPException(status_code=422, detail="Search query cannot be empty")


    term = q.strip().lower()
    if not term:
        raise HTTPException(status_code=422, detail="Search query cannot be empty")

    def matches(item):
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        return term in str(item).lower()
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    def in_date_range(item, *date_fields):
        value = next((item.get(field) for field in date_fields if item.get(field)), None)
        if value is None:
            return not start_date and not end_date
        try:
            if isinstance(value, (int, float)):
                date_value = datetime.fromtimestamp(
                    value / 1000 if value > 10_000_000_000 else value,
                    tz=timezone.utc,
                ).date()
            else:
                date_value = datetime.fromisoformat(
                    str(value).replace("Z", "+00:00")
                ).date()
            if start_date and date_value < datetime.fromisoformat(start_date).date():
                return False
            if end_date and date_value > datetime.fromisoformat(end_date).date():
                return False
            return True
        except (ValueError, TypeError, OverflowError):
            return False
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard


    results = {"incidents": [], "evidence": [], "threats": []}


    results = {"incidents": [], "evidence": [], "threats": []}

    if record_type in ("all", "incidents"):
        for item in incidents.get_feed().get("incidents", []):
            try:
                require_incident_scope(principal, item)
            except HTTPException:
                continue
            if matches(item) and in_date_range(item, "opened_at", "updated_at"):
                results["incidents"].append({
                    "id": item.get("id"),
                    "type": "incident",
                    "title": item.get("title"),
                    "description": item.get("description"),
                    "url": f"/incidents/{item.get('id')}",
                    "record": redact_incident(item, principal),
                })
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    if record_type in ("all", "evidence"):
        for item in evidence_service.list_evidence():
            try:
                incident_id = item.get("incident_id")
                incident = incidents.get_incident(incident_id) if incident_id else None
                if not incident:
                    continue
                require_region_access(incident.get("region", ""), principal)
                require_incident_scope(principal, incident)
            except HTTPException:
                continue
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



            if matches(item) and in_date_range(item, "ingested_at", "created_at"):
                results["evidence"].append({
                    "id": item.get("id"),
                    "type": "evidence",
                    "title": item.get("filename") or item.get("name") or item.get("id"),
                    "url": f"/evidence/{item.get('id')}",
                    "record": item,
                })
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    if record_type in ("all", "threats"):
        # Draft advisories are restricted to administrators and commanders.
        if principal.role in ("admin", "commander"):
            for item in regional_threat_mesh.list_micro_advisories(
                status="PUBLISHED_ACTIVE"
            ):
                data = item.model_dump()
                if matches(data) and in_date_range(data, "drafted_at", "published_at"):
                    results["threats"].append({
                        "id": data.get("id"),
                        "type": "threat",
                        "title": data.get("title") or data.get("scam_type") or data.get("id"),
                        "url": f"/threat-mesh/advisories/{data.get('id')}",
                        "record": data,
                    })
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard



    return {
        "query": q,
        "record_type": record_type,
        "total": sum(len(items) for items in results.values()),
        "results": results,
        "message": (
            "No matching records found. Try different keywords or adjust your filters."
            if not any(results.values()) else None
        ),
    }
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard





    return {"region": region, "officers_on_duty": payload.officers_on_duty}


    return {"region": region, "officers_on_duty": payload.officers_on_duty}

