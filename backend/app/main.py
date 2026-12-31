import json
import logging
import os
import threading
import time
import uuid
from collections import defaultdict, deque

from fastapi.responses import JSONResponse

from app.routers import notification_delivery
from app.routers import region_failover
from app.routers import threat_intelligence
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware


from app.routers import (
    advisory,
    cfcfrms_outbox,
    extension_guardian,
    permission_auditor,
    risk_propagation,

    jurisdiction,
    response_teams,
    mutual_aid,
    geofence,
    alerts,
    triage,
    drills,
    multilingual_asr,
    live_call_safety,
    incident_notifications,
    official_contacts,
    dpdp,
    evidence,
    evidence_affidavit,
    cli_spoof,
    syndicate_triage,
    mule_freeze,

    webhooks,

    provenance,
    regional_threat_mesh,
    takedown,
    field_seizure,
    emergency_killswitch,
    voice_deepfake,

    advisory_subscriptions,
    analytics_heatmap,
    audio_forensics,
    audit_export,
    audit_ledger,
    auth_security,
    chunked_evidence,
    citizen,
    cli_spoof,
    coercion_scorer,
    complaint_packet,
    cooloff_guard,
    crdt_sync,
    credential_broker,
    currency,
    currency_batch,
    custom_detection_rules,
    cyberbullying,
    detection_performance,
    distributed_tracing,
    doc_verifier,
    domain_intel,
    dpdp,
    dpdp_retention,
    drills,
    email_forensics,
    emergency_killswitch,
    entity_resolution,
    evidence,
    evidence_affidavit,
    evidence_vault,
    export_redaction,
    field_seizure,
    freeze_notice,
    geofence,
    graph,
    graph_occ,
    graph_simulator,
    guardian_alert,
    honeypot,
    identity_verifier,
    impersonation,
    incident_notifications,
    incident_playbooks,
    incidents,
    job_verify,
    jurisdiction,
    live_call_safety,
    llm,
    maintenance,
    merkle_affidavit,
    money_flow,
    money_trail,
    mule_freeze,
    multilingual_asr,
    mutual_aid,
    ncrp_drafter,
    official_contacts,
    officer,
    policy_admin,
    preparedness,
    privacy_threat_bloom,
    provenance,
    rat_shield,
    recovery,
    region_failover,
    regional_threat_mesh,
    remote_guard,
    reputation,
    response_teams,
    rule_benchmark,
    rule_versioning,
    scam,
    security_config_drift,
    security_event_correlation,
    shift_handover,
    sim_swap_warning,
    simulator,
    sla_escalation,
    smishing_guard,
    sms_header_verifier,
    spatial_intelligence,
    stage_uniform_inspector,
    syndicate_honeypot,
    syndicate_triage,
    takedown,
    telecom_correlator,
    telecom_verify,
    telephony_honeypot,
    tenant_workload,
    threat_intelligence,
    threat_pipeline,
    training_drills,
    triage,
    upi_inspector,
    url_check,
    velocity_smurf,
    vernacular_alerts,
    voice_deepfake,
    voice_fingerprint,
    voice_safety_hotline,
    wallet_inspector,

    job_verify,
    cyberbullying,
    email_forensics,
    impersonation,
    money_flow,
    identity_verifier,
    sim_swap_warning,


    webhook_security,
    ws_pubsub,


    multimedia_verification,

)
from app.routers.audit import router as audit_router
from app.security import try_resolve_optional_principal
from app.services import audit, audit_ledger_db
from app.services import distributed_tracing as _tracing
from app.services.cfcfrms_gateway import cfcfrms_outbox_api_router, cfcfrms_router
from app.services.maintenance import maintenance_store

logger = logging.getLogger(__name__)

app = FastAPI(
    title="KshemOS API",
    description=(
        "AI operating system for digital public safety — digital-arrest scam "
        "detection, counterfeit currency scanning, fraud-graph intelligence, "
        "citizen assistant, and officer copilot, wired together as a set of "
        "collaborating agents."
    ),
    version="0.1.0",
)


# Centralized structured API error responses.
_HTTP_ERROR_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHORIZED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
}


def _error_response(code: str, message: str, status_code: int, details=None):
    error = {
        "code": code,
        "message": message,
    }
    if details is not None:
        error["details"] = details

    return JSONResponse(
        status_code=status_code,
        content={"error": error},
    )


@app.exception_handler(StarletteHTTPException)
async def structured_http_exception_handler(request: Request, exc: StarletteHTTPException):
    code = _HTTP_ERROR_CODES.get(
        exc.status_code,
        "SERVER_ERROR" if exc.status_code >= 500 else "HTTP_ERROR",
    )
    message = (
        "An internal server error occurred."
        if exc.status_code >= 500
        else str(exc.detail)
    )

    return _error_response(
        code,
        message,
        exc.status_code,
    )


@app.exception_handler(RequestValidationError)
async def structured_validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
):
    details = [
        {
            "field": ".".join(str(part) for part in error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]

    return _error_response(
        "VALIDATION_ERROR",
        "Request validation failed.",
        422,
        details,
    )


@app.exception_handler(Exception)
async def structured_unexpected_exception_handler(
    request: Request,
    exc: Exception,
):
    logger.exception("Unhandled API exception")

    return _error_response(
        "INTERNAL_SERVER_ERROR",
        "An unexpected server error occurred.",
        500,
    )


# Configurable in-memory API rate limiting.
_RATE_WINDOW = max(1, int(os.getenv("API_RATE_LIMIT_WINDOW", "60")))
_DEFAULT_RATE_LIMIT = max(1, int(os.getenv("API_RATE_LIMIT_REQUESTS", "120")))
_RATE_RULES = json.loads(os.getenv("API_RATE_LIMIT_RULES", "{}"))
_TRUSTED_IPS = {
    ip.strip()
    for ip in os.getenv("API_RATE_LIMIT_TRUSTED_IPS", "").split(",")
    if ip.strip()
}
_rate_requests = defaultdict(deque)
_rate_violations = defaultdict(int)
_rate_lock = threading.Lock()


@app.middleware("http")
async def api_rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    path = request.url.path

    if client_ip in _TRUSTED_IPS:
        return await call_next(request)

    matching_rules = [
        (prefix, limit)
        for prefix, limit in _RATE_RULES.items()
        if path.startswith(prefix)
    ]
    limit = (
        int(max(matching_rules, key=lambda rule: len(rule[0]))[1])
        if matching_rules
        else _DEFAULT_RATE_LIMIT
    )
    limit = max(1, limit)

    now = time.monotonic()
    key = (client_ip, path)

    with _rate_lock:
        requests = _rate_requests[key]

        while requests and now - requests[0] >= _RATE_WINDOW:
            requests.popleft()

        if len(requests) >= limit:
            retry_after = max(1, int(_RATE_WINDOW - (now - requests[0]) + 0.999))
            _rate_violations[key] += 1

            if _rate_violations[key] in (1, 5, 10) or _rate_violations[key] % 25 == 0:
                logging.warning(
                    "Repeated API rate-limit violations: client=%s path=%s count=%s",
                    client_ip,
                    path,
                    _rate_violations[key],
                )

            return JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please try again later."},
                headers={"Retry-After": str(retry_after)},
            )

        requests.append(now)

    return await call_next(request)


from app.middleware.rate_limit import (
    RateLimitMiddleware,
    rate_limit_telemetry,
)

# Permissive CORS for hackathon demo purposes — tighten before any real deployment.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)

# Register National Cyber Crime Reporting Portal (1930) Bi-directional Gateway
app.include_router(cfcfrms_router)
app.include_router(credential_broker.router)
app.include_router(cfcfrms_outbox_api_router)

app.include_router(scam.router)
app.include_router(currency.router)
app.include_router(graph.router)
app.include_router(citizen.router)
app.include_router(officer.router)
app.include_router(response_teams.router)
app.include_router(llm.router)
app.include_router(incidents.router)
app.include_router(incident_playbooks.router)
app.include_router(money_trail.router)
app.include_router(money_trail.money_router)
app.include_router(advisory.router)
app.include_router(jurisdiction.router)
app.include_router(mutual_aid.router)
app.include_router(geofence.router)
app.include_router(alerts.router)
app.include_router(triage.router)
app.include_router(drills.router)
app.include_router(training_drills.router)
app.include_router(multilingual_asr.router)
app.include_router(live_call_safety.router)
app.include_router(incident_notifications.router)
app.include_router(notification_delivery.router)
app.include_router(official_contacts.router)
app.include_router(dpdp.router)
app.include_router(evidence.router)
app.include_router(evidence_affidavit.router)
app.include_router(cli_spoof.router)
app.include_router(syndicate_triage.router)
app.include_router(syndicate_triage.webhook_router)
app.include_router(mule_freeze.router)
app.include_router(multimedia_verification.router)
app.include_router(provenance.router)
app.include_router(regional_threat_mesh.router)
app.include_router(takedown.router)
app.include_router(field_seizure.router)
app.include_router(emergency_killswitch.router)
app.include_router(voice_deepfake.router)
app.include_router(advisory_subscriptions.router)
app.include_router(voice_fingerprint.router)
app.include_router(syndicate_honeypot.router)
app.include_router(telephony_honeypot.router)
app.include_router(sms_header_verifier.router)
app.include_router(sms_header_verifier.sms_fusion_router)
from app.routers.safety_cards import safety_rat_router
app.include_router(safety_rat_router)
from app.routers.doc_verifier import warrants_router
app.include_router(warrants_router)
app.include_router(extension_guardian.router)
app.include_router(smishing_guard.router)
app.include_router(shift_handover.router)
app.include_router(reputation.router)
app.include_router(cooloff_guard.router)
app.include_router(cooloff_guard.policy_cooloff_router)
from app.routers.coercion_scorer import transcript_coercion_router
app.include_router(transcript_coercion_router)
app.include_router(doc_verifier.router)
app.include_router(voice_safety_hotline.router)
app.include_router(spatial_intelligence.router)
app.include_router(analytics_heatmap.router)
app.include_router(guardian_alert.router)
from app.routers.complaint_packet import packets_router
app.include_router(packets_router)
app.include_router(stage_uniform_inspector.router)
app.include_router(evidence_vault.router)
app.include_router(remote_guard.router)
app.include_router(coercion_scorer.router)
app.include_router(telecom_correlator.router)
app.include_router(graph_occ.router)
app.include_router(cfcfrms_outbox.router)
app.include_router(audit_ledger.router)
app.include_router(ncrp_drafter.router)
app.include_router(crdt_sync.router)
from app.routers.field_seizure import sync_crdt_router
app.include_router(sync_crdt_router)
app.include_router(auth_security.router)
app.include_router(domain_intel.router)
app.include_router(chunked_evidence.router)
app.include_router(webhook_security.router)
app.include_router(rule_versioning.router)
app.include_router(custom_detection_rules.router)
app.include_router(dpdp_retention.router)
app.include_router(ws_pubsub.router)
app.include_router(honeypot.router)
app.include_router(velocity_smurf.router)
app.include_router(merkle_affidavit.router)
app.include_router(privacy_threat_bloom.router)
app.include_router(sla_escalation.router)
app.include_router(entity_resolution.router)
app.include_router(audio_forensics.router)
app.include_router(complaint_packet.router)
app.include_router(currency_batch.router)
app.include_router(freeze_notice.router)
app.include_router(graph_simulator.router)
app.include_router(rat_shield.router)
app.include_router(rule_benchmark.router)
app.include_router(simulator.router)
app.include_router(telecom_verify.router)
app.include_router(upi_inspector.router)
app.include_router(vernacular_alerts.router)
app.include_router(threat_pipeline.router)
app.include_router(security_event_correlation.router)
app.include_router(detection_performance.router)
app.include_router(url_check.router)
app.include_router(distributed_tracing.router)
app.include_router(tenant_workload.router)
app.include_router(recovery.router)
app.include_router(wallet_inspector.router)
app.include_router(job_verify.router)
app.include_router(cyberbullying.router)
app.include_router(email_forensics.router)
app.include_router(impersonation.router)
app.include_router(money_flow.router)
app.include_router(identity_verifier.router)
app.include_router(sim_swap_warning.router)
app.include_router(preparedness.router)
app.include_router(permission_auditor.router)
app.include_router(risk_propagation.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "service": "KshemOS API",
        "status": "ok",
        "docs": "/docs",
    }


@app.get("/api/admin/rate-limit/metrics", tags=["Admin"])
def rate_limit_metrics(request: Request, hours: int = 24):
    if hours < 1 or hours > 720:
        return JSONResponse(
            status_code=400,
            content={"detail": "hours must be between 1 and 720"},
        )

    principal = try_resolve_optional_principal(
        request.headers.get("authorization")
    )

    if principal is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Authentication required"},
        )

    if principal.role != "admin":
        return JSONResponse(
            status_code=403,
            content={"detail": "Admin access required"},
        )

    return rate_limit_telemetry.dashboard_snapshot(hours)


# ============================================================
# CENTRALIZED AUDIT LOGGING & COMPLIANCE
# ============================================================


@app.middleware("http")
async def maintenance_mode_middleware(request: Request, call_next):
    """Block non-admin API writes while maintenance mode is enabled."""

    path = request.url.path
    method = request.method.upper()

    if not path.startswith("/api/") or method in {"GET", "HEAD", "OPTIONS"}:
        return await call_next(request)

    state = maintenance_store.get_state()
    if not state["enabled"]:
        return await call_next(request)

    principal = try_resolve_optional_principal(request.headers.get("authorization"))

    if principal is not None and principal.role == "admin":
        return await call_next(request)

    audit.record_event(
        actor_id=principal.officer_id or principal.subject if principal else "anonymous",
        actor_role=principal.role if principal else "unknown",
        action="MAINTENANCE_WRITE_BLOCKED",
        resource_type="system_maintenance",
        resource_id=path,
        outcome="denied",
        metadata={"method": method, "announcement": state["announcement"]},
        source="maintenance_middleware",
    )

    return JSONResponse(
        status_code=503,
        content={
            "detail": "System is temporarily in maintenance mode. Write operations are unavailable.",
            "maintenance": True,
            "announcement": state["announcement"],
        },
        headers={"Retry-After": "300"},
    )


@app.middleware("http")
async def audit_api_requests(request: Request, call_next):
    """Capture API request activity with verified principal attribution in audit stores."""

    path = request.url.path
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

    # Prevent recursive logging of audit API requests.
    if (
        not path.startswith("/api/")
        or path.startswith("/api/audit/")
        or path.startswith("/api/audit-ledger/")
        or request.method == "OPTIONS"
    ):
        response = await call_next(request)
        response.headers.setdefault("X-Request-ID", request_id)
        return response

    parts = path.strip("/").split("/")
    resource_type = parts[1] if len(parts) > 1 else "unknown"

    def resolve_verified_actor() -> tuple[str, str, str | None, str]:
        principal = getattr(request.state, "principal", None)
        if principal is None:
            principal = try_resolve_optional_principal(request.headers.get("authorization"))
        if principal is not None:
            actor = principal.officer_id or principal.subject or "authenticated"
            return actor, principal.role, principal.jti, principal.auth_method
        return "anonymous", "unknown", None, "none"

    def record_request(status_code, exception_type=None):
        if status_code in (401, 403):
            outcome = "denied"
        elif status_code >= 400:
            outcome = "failure"
        else:
            outcome = "success"

        actor_id, actor_role, jti, auth_method = resolve_verified_actor()
        metadata = {
            "method": request.method,
            "path": path,
            "http_status": status_code,
            "request_id": request_id,
            "auth_method": auth_method,
        }
        if jti:
            metadata["jti"] = jti
        if exception_type:
            metadata["exception_type"] = exception_type

        try:
            audit.record_event(
                actor_id=actor_id,
                actor_role=actor_role,
                action=f"HTTP_{request.method}",
                resource_type=resource_type,
                resource_id=path,
                outcome=outcome,
                metadata=metadata,
                source="http_middleware",
            )
        except Exception:
            logger.exception("In-memory audit event recording failed")

        try:
            audit_ledger_db.persistent_audit_ledger.append_event(
                actor_id=actor_id,
                actor_role=actor_role,
                action=f"HTTP_{request.method}",
                resource_type=resource_type,
                outcome=outcome,
                metadata=metadata,
            )
        except Exception:
            logger.exception("Persistent audit ledger recording failed")

    try:
        response = await call_next(request)
    except Exception as exc:
        record_request(500, type(exc).__name__)
        raise

    record_request(response.status_code)
    response.headers.setdefault("X-Request-ID", request_id)

    return response


# Register centralized audit API.
app.include_router(audit_router)


app.include_router(webhooks.router)

# Case audit-chain routes (/{incident_id}). Included AFTER audit_router so its
# exact GET /events and GET /integrity routes win over the {incident_id} param.
app.include_router(audit_export.router)

app.include_router(threat_intelligence.router)

# Fine-grained authorized evidence export endpoints.
app.include_router(export_redaction.router)

app.include_router(policy_admin.router)

# Multi-region ownership and failover API.
app.include_router(region_failover.router)
app.include_router(incident_playbooks.management_router)
app.include_router(security_config_drift.router)

# Distributed trace correlation middleware.
@app.middleware("http")
async def distributed_trace_middleware(request: Request, call_next):
    incoming = request.headers.get("traceparent")
    trace = _tracing.start_trace(incoming)
    token = _tracing.set_current_trace(trace)
    started = time.perf_counter()
    response = None
    outcome = "ok"

    try:
        response = await call_next(request)
        if response.status_code >= 500:
            outcome = "error"
        return response
    except Exception:
        outcome = "error"
        raise
    finally:
        duration = (time.perf_counter() - started) * 1000
        try:
            principal = try_resolve_optional_principal(request.headers.get("authorization"))
            tenant_id = principal.tenant_id if principal else None
            _tracing.record_span(
                trace,
                service="api",
                operation=request.method,
                status=outcome,
                duration_ms=duration,
                tenant_id=tenant_id,
                attributes={
                    "route": getattr(request.scope.get("route"), "path", "/unmatched"),
                    "method": request.method,
                    "http_status": response.status_code if response else 500,
                },
            )
            if response is not None:
                response.headers["X-Trace-ID"] = trace["trace_id"]
                response.headers["traceparent"] = (
                    f"00-{trace['trace_id']}-{trace['span_id']}-"
                    f"{'01' if trace['sampled'] else '00'}"
                )
        except Exception:
            logger.exception("Trace recording failed")
        finally:
            _tracing.reset_current_trace(token)




app.include_router(maintenance.router)

