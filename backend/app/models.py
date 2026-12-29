"""
Pydantic models shared across KshemOS backend routers.
"""
from __future__ import annotations
import math
import uuid
from mimetypes import guess_type
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from datetime import datetime, timezone

# ---------- Scam / Digital Arrest Agent ----------

class ScamAnalyzeRequest(BaseModel):
    transcript: str = Field(..., description="Live or recorded call transcript text")
    caller_number: Optional[str] = Field(None, description="Caller phone number, if known")
    caller_claims_to_be: Optional[str] = Field(
        None, description="What the caller claims to be, e.g. 'CBI officer'"
    )
    model_version: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class ScamBaselineComparison(BaseModel):
    baseline_version: str
    baseline_score: int
    baseline_band: str
    score_delta: int
    divergence_rationale: str


class ScamAnalyzeResponse(BaseModel):
    risk_score: int = Field(..., ge=0, le=100)
    risk_band: Literal["low", "medium", "high", "critical", "inconclusive"]
    matched_patterns: List[str]
    matched_known_scam_similarity: float
    recommendation: str
    explanation: str
    model_version: str
    confidence: float = Field(..., ge=0, le=1)
    is_inconclusive: bool
    inconclusive_reason: Optional[str] = None
    contributing_signals: Dict[str, float] = Field(default_factory=dict)
    baseline_comparison: Optional[ScamBaselineComparison] = None


class ScamThresholdUpdate(BaseModel):
    critical: Optional[int] = Field(None, ge=0, le=100)
    high: Optional[int] = Field(None, ge=0, le=100)
    medium: Optional[int] = Field(None, ge=0, le=100)
    inconclusive_min_words: Optional[int] = Field(None, ge=1)
    confidence_cutoff: Optional[float] = Field(None, ge=0, le=1)


class ModelConfigUpdateRequest(BaseModel):
    active_version: Optional[str] = None
    thresholds: Optional[ScamThresholdUpdate] = None
    fallback_enabled: Optional[bool] = None


class ModelRollbackRequest(BaseModel):
    target_version: str = "v1.0-legacy-rules"
    reason: str = "Operator manual rollback"


class BenchmarkCaseResult(BaseModel):
    case_id: str
    category: str
    ground_truth_label: str
    predicted_band: str
    risk_score: int
    confidence: float
    is_correct: bool
    model_version: str


class BenchmarkEvaluationResponse(BaseModel):
    model_version: str
    total_cases: int
    correct_predictions: int
    accuracy: float
    inconclusive_count: int
    false_positives: int
    false_negatives: int
    baseline_accuracy_v1: float
    improvement_over_baseline: float
    cases: List[BenchmarkCaseResult]
    evaluated_at: int


# ---------- Counterfeit Currency Agent ----------

class CurrencyScanResponse(BaseModel):
    verdict: str  # "inconclusive" until a validated model is available
    confidence: float
    reasons: list[str]
    signals: dict
    quality_status: str
    quality_checks: dict
    model_version: str
    analysis_status: str
    recapture_guidance: list[str] = Field(default_factory=list)

# ---------- Fraud Graph Agent ----------

class GraphEdgeExplanation(BaseModel):
    edge_id: str
    source: str
    target: str
    relationship_type: str
    source_signal: str = Field(..., min_length=1)
    observed_at: datetime
    confidence: float = Field(..., ge=0, le=1)
    provenance: str
    annotation: str = Field(..., min_length=1)


class GraphPathExplanation(BaseModel):
    accounts: list[str]
    edge_ids: list[str]
    edge_explanations: list[GraphEdgeExplanation] = Field(
        default_factory=list
    )


class RingLookupResponse(BaseModel):
    account_id: str
    is_flagged: bool
    mule_probability: float
    ring_id: Optional[str]
    connected_accounts: list[str]
    shared_signals: list[str]

    edges: list[GraphEdgeExplanation] = Field(
        default_factory=list
    )

    paths: list[GraphPathExplanation] = Field(
        default_factory=list
    )

# ---------- Fraud Graph Analyst Reviews ----------

ReviewDecision = Literal["confirm", "dispute", "reject"]


class GraphReviewRequest(BaseModel):
    decision: ReviewDecision
    reason: str = Field(..., min_length=1, max_length=2000)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A review reason is required")
        return value


class GraphReviewReversalRequest(BaseModel):
    reason: str = Field(..., min_length=1, max_length=2000)

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A reversal reason is required")
        return value


class GraphReviewEvent(BaseModel):
    event_id: str
    edge_id: str
    event_type: Literal["decision", "reversal"]
    decision: Optional[ReviewDecision] = None
    reason: str
    analyst_id: str
    created_at: datetime
    reverses_event_id: Optional[str] = None
    previous_hash: str
    integrity_hash: str


class GraphReviewHistoryResponse(BaseModel):
    edge_id: str
    events: list[GraphReviewEvent]
    current_decision: Optional[ReviewDecision] = None


class GraphReviewEvaluationRecord(BaseModel):
    edge_id: str
    review_event_id: str
    relationship_type: str
    provenance: str
    decision: ReviewDecision
    evaluation_label: Optional[Literal["positive", "negative"]] = None
    eligible_for_binary_evaluation: bool
    reviewed_at: datetime


class GraphReviewEvaluationExport(BaseModel):
    generated_at: datetime
    total: int
    records: list[GraphReviewEvaluationRecord]

# ---------- Citizen Assistant Agent ----------

class CitizenReportRequest(BaseModel):
    reporter_name: str
    language: str = Field("English", description="Preferred reply language")
    category: str = Field(..., description="scam_call | counterfeit | fraud_tx | other")
    description: str
    region: Optional[str] = Field(None, description="Operational region the incident belongs to")


class CitizenReportResponse(BaseModel):
    report_id: str
    incident_id: str
    acknowledgement: str
    draft_fir: str


class CitizenAskRequest(BaseModel):
    question: str
    language: str = Field("English", description="Preferred reply language")


class CitizenAskResponse(BaseModel):
    answer: str


# ---------- Officer Copilot ----------

class CaseSummaryResponse(BaseModel):
    case_id: str
    priority: str
    summary: str
    suggested_next_steps: list[str]


# ---------- Operational Incident Dashboard ----------

Severity = Literal["critical", "high", "medium", "low"]
IncidentStatus = Literal["new", "triaged", "in_progress", "escalated", "resolved"]


class IncidentHandoff(BaseModel):
    previous_analyst: str = Field(..., min_length=1)
    receiving_analyst: str = Field(..., min_length=1)
    summary: str = Field(..., min_length=1)
    pending_actions: List[str] = Field(default_factory=list)
    investigation_notes: str = ""
    status: Optional[IncidentStatus] = None
    severity: Optional[Severity] = None
    created_at: Optional[int] = None

    @field_validator("previous_analyst", "receiving_analyst", "summary")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty")
        return value

    @field_validator("pending_actions")
    @classmethod
    def validate_pending_actions(cls, value: List[str]) -> List[str]:
        value = [item.strip() for item in value]
        if any(not item for item in value):
            raise ValueError("Pending actions cannot be empty")
        return value


class Incident(BaseModel):
    id: str
    report_id: Optional[str]
    title: str
    description: str
    category: str
    severity: Severity
    previous_severity: Optional[Severity]
    region: str
    status: IncidentStatus
    assigned_to: Optional[str]
    linked_account: Optional[str]
    opened_at: int = Field(..., description="Epoch milliseconds")
    first_response_at: Optional[int]
    resolved_at: Optional[int]
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard

    resolution_review_status: str = "not_reviewed"
    resolution_reviews: list[dict] = []



    resolution_review_status: str = "not_reviewed"
    resolution_reviews: list[dict] = Field(default_factory=list)
    closure_requirements: list[str] = Field(default_factory=list)
    closure_checklist: dict[str, bool] = Field(default_factory=dict)
    response_target_ms: Optional[int] = None
    resolution_target_ms: Optional[int] = None
    response_due_at: Optional[int] = None
    resolution_due_at: Optional[int] = None

    updated_at: Optional[int] = Field(
        None, description="Epoch milliseconds of the last mutation"
    )
    version: int = Field(
        1, description="Monotonic server version used for optimistic concurrency"
    )
    notes: List[str] = Field(default_factory=list)
    handoffs: List[IncidentHandoff] = Field(default_factory=list)
    lifecycle_state: Literal["open", "under_investigation", "resolved", "archived"] = "open"
    lifecycle_history: List[Dict[str, Any]] = Field(default_factory=list)
    alert_lifecycle_state: Literal[
        "new", "acknowledged", "investigating",
        "escalated", "resolved", "false_positive"
    ] = "new"
    alert_lifecycle_history: List[Dict[str, Any]] = Field(default_factory=list)
    voiceprint_match: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Acoustic syndicate voiceprint fingerprint match details and repeat caller cross-links",
    )
    triage: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Automated risk assessment, contributing factors, and override history",
    )



class IncidentCreateRequest(BaseModel):
    category: str = Field(..., description="scam_call | counterfeit | fraud_tx | other")
    description: str = Field(..., min_length=1)
    region: Optional[str] = None
    report_id: Optional[str] = None
    linked_account: Optional[str] = None
    operation_id: Optional[str] = Field(
        None,
        description="Client-generated idempotency key for offline/sync retries",
    )


class InvestigationLifecycleRequest(BaseModel):
    target_state: Literal["open", "under_investigation", "resolved", "archived"]
    reason: Optional[str] = Field(None, max_length=1000)


class AlertLifecycleRequest(BaseModel):
    target_state: Literal[
        "new", "acknowledged", "investigating",
        "escalated", "resolved", "false_positive"
    ]
    notes: Optional[str] = Field(None, max_length=1000)


class IncidentUpdateRequest(BaseModel):
    handoff: Optional[IncidentHandoff] = None
    status: Optional[IncidentStatus] = None
    severity: Optional[Severity] = None
    assigned_to: Optional[str] = Field(None, description="Officer code; empty string unassigns")
    linked_account: Optional[str] = Field(None, description="Account ID; empty string unlinks")
    closure_requirements: Optional[list[str]] = None
    closure_checklist: Optional[dict[str, bool]] = None
    notes: Optional[str] = Field(
        None, description="Append a field note to the incident timeline"
    )
    expected_version: Optional[int] = Field(None, description="Client's expected version for concurrency checking")
    force: bool = Field(False, description="Override concurrency conflict if true")
    operation_id: Optional[str] = Field(
        None,
        description="Client-generated idempotency key for offline/sync retries",
    )


class SyncQueueItem(BaseModel):
    queue_id: str
    action: Literal["create", "update"]
    incident_id: Optional[str] = None
    local_incident_id: Optional[str] = Field(
        None,
        description="Temporary offline ID used to resolve updates queued against an unsynced create",
    )
    create_payload: Optional[IncidentCreateRequest] = None
    changes: Optional[IncidentUpdateRequest] = None
    expected_version: Optional[int] = None
    client_timestamp: Optional[int] = None
    operation_id: Optional[str] = None
    force: bool = False


class SyncBatchRequest(BaseModel):
    items: list[SyncQueueItem]


class SyncBatchResponse(BaseModel):
    applied_count: int
    conflict_count: int
    failed_count: int
    replayed_count: int = 0
    results: list[dict[str, Any]]
    server_time: Optional[int] = None


class RegionStaffing(BaseModel):
    region: str
    officers_on_duty: int


class StaffingUpdateRequest(BaseModel):
    officers_on_duty: int = Field(..., ge=0, le=500)


class IncidentFeedResponse(BaseModel):
    regions: list[str]
    staffing: list[RegionStaffing]
    incidents: list[Incident]


# ---------- Geofencing & Alerts Models ----------

class PointCoordinate(BaseModel):
    lat: float
    lng: float


class GeofenceBoundary(BaseModel):
    id: str
    name: str
    zone_type: Literal["hotspot", "safe_zone", "transit_corridor", "financial_district"]
    center_lat: float
    center_lng: float
    radius_km: float
    polygon: Optional[list[PointCoordinate]] = None
    active: bool = True


class GeofenceRule(BaseModel):
    id: str
    name: Optional[str] = None
    boundary_id: Optional[str] = None
    geofence_id: Optional[str] = None
    team: Optional[str] = "*"
    event_type: Optional[str] = None
    event_types: Optional[list[str]] = Field(default_factory=lambda: ["entry"])
    dwell_threshold_seconds: Optional[int] = 0
    alert_severity: str = "medium"
    enabled: bool = True


class LocationPingRequest(BaseModel):
    unit_id: Optional[str] = None
    entity_id: Optional[str] = None
    team: Optional[str] = None
    lat: float
    lng: float
    accuracy_m: Optional[float] = None
    heading: Optional[float] = None
    timestamp: Optional[int] = None


class GeofenceAlert(BaseModel):
    alert_id: str
    unit_id: str
    boundary_id: str
    boundary_name: str
    event_type: Literal["entry", "exit", "dwell"]
    lat: float
    lng: float
    timestamp: int
    severity: Literal["low", "medium", "high", "critical"]
    acknowledged: bool = False


class LocationPingResponse(BaseModel):
    received: bool
    alerts_triggered: list[GeofenceAlert] = Field(default_factory=list)


class AlertDispatchPayload(BaseModel):
    alert_id: str
    title: str
    severity: Literal["low", "medium", "high", "critical"]
    region: str
    category: str
    source: str
    timestamp: int
    payload: dict[str, Any] = Field(default_factory=dict)


class AlertAckRequest(BaseModel):
    officer_id: str
    notes: Optional[str] = None


class AlertRoutingAuditEntry(BaseModel):
    alert_id: str
    routed_to: str
    routed_at: int
    rule_matched: str


class AlertDispatchResponse(BaseModel):
    status: str
    dispatched_to: list[str]


class TriageScoreRequest(BaseModel):
    incident_id: str
    factors: dict[str, Any] = Field(default_factory=dict)


class SeverityOverrideRequest(BaseModel):
    new_severity: Literal["low", "medium", "high", "critical"]
    reason: str
    officer_id: Optional[str] = None


class IncidentTriageResponse(BaseModel):
    incident_id: str
    calculated_severity: Literal["low", "medium", "high", "critical"]
    confidence: float
    priority_rank: int
    rationale: list[str]


# ---------- Public Advisory & Geo-Targeted Emergency Broadcast ----------

class SeniorCenterPOI(BaseModel):
    name: str
    lat: float
    lng: float
    capacity_beds: int
    contact_phone: Optional[str] = None


class PerimeterTargeting(BaseModel):
    targeting_type: str = Field("service_area", description="service_area | custom_perimeter | all_regions")
    service_area_id: Optional[str] = Field("SA-CENTRAL-01", description="Service Area ID from boundary registry")
    service_area_name: Optional[str] = Field("Central Secretariat Cyber Command")
    region: Optional[str] = Field("Central Zone")
    center_lat: Optional[float] = Field(28.6139)
    center_lng: Optional[float] = Field(77.2090)
    radius_km: Optional[float] = Field(4.5)
    postal_pincodes: List[str] = Field(default_factory=lambda: ["110001", "110002", "110005"])
    estimated_citizens: int = Field(14500)
    senior_centers_count: int = Field(6)
    senior_centers: List[SeniorCenterPOI] = Field(default_factory=list)
    merchant_nodes_count: int = Field(195)
    bank_branches_count: int = Field(48)
    primary_station: Optional[str] = Field("Central Cyber Cell Desk, Barakhamba Road")


class ChannelConfig(BaseModel):
    sms_gateway: bool = Field(True, description="CDAC/TRAI National Emergency SMS Pipeline")
    whatsapp_emergency: bool = Field(True, description="Meta Verified Gov Emergency Broadcast")
    push_notifications: bool = Field(True, description="KshemOS Priority Mobile APNS/FCM Push")
    portal_header_banner: bool = Field(True, description="Citizen Portal & HQ Sticky Emergency Marquee")


class DualAuthorization(BaseModel):
    requires_dual_auth: bool = Field(True, description="True for critical/high severity or large audience")
    authorizer_1_badge: Optional[str] = Field(None, description="Badge ID of first authorizing officer")
    authorizer_1_name: Optional[str] = Field(None)
    authorizer_1_role: Optional[str] = Field(None)
    authorizer_1_timestamp: Optional[str] = Field(None)
    authorizer_2_badge: Optional[str] = Field(None, description="Badge ID of second authorizing officer")
    authorizer_2_name: Optional[str] = Field(None)
    authorizer_2_role: Optional[str] = Field(None)
    authorizer_2_timestamp: Optional[str] = Field(None)
    is_fully_authorized: bool = Field(False)
    rejection_reason: Optional[str] = Field(None)


class ChannelTelemetryItem(BaseModel):
    channel: str
    channel_name: str
    dispatched: int = 0
    delivered: int = 0
    read: int = 0
    failed: int = 0
    delivery_rate_pct: float = 0.0


class DeliveryTelemetry(BaseModel):
    dispatched: int = 0
    delivered: int = 0
    read: int = 0
    failed: int = 0
    linked_citizen_reports: int = 0
    delivery_rate_pct: float = 0.0
    read_rate_pct: float = 0.0
    channels: Dict[str, ChannelTelemetryItem] = Field(default_factory=dict)


class AdvisoryCreate(BaseModel):
    title: str = Field(..., description="Advisory bulletin title")
    description: str = Field(..., description="Detailed warning and safety guidance")
    severity: str = Field("medium", description="Severity level: low | medium | high | critical")
    affected_location: str = Field("Central Zone", description="Impacted region or location")
    target_audience: str = Field("citizens", description="Audience: citizens | banks | telecom | officers | all")
    template_type: Optional[str] = Field(None, description="Optional emergency template ID used")
    targeting: Optional[PerimeterTargeting] = Field(default_factory=PerimeterTargeting)
    channels: Optional[ChannelConfig] = Field(default_factory=ChannelConfig)
    created_by_badge: Optional[str] = Field("BADGE-CMD-701")
    created_by_name: Optional[str] = Field("Commander Rajesh Varma")
    source: Optional[str] = Field("Cyber Public Safety Command, New Delhi")
    expires_in_hours: Optional[int] = Field(48, description="Validity duration before expiration in hours")


class AdvisoryStatusUpdate(BaseModel):
    status: str = Field(..., description="Status: draft | pending_approval | pending_second_authorization | approved | dispatched | published | rejected")
    reviewer_notes: Optional[str] = Field(None, description="Optional notes regarding approval/rejection")


class AuthorizeBroadcastRequest(BaseModel):
    authorizer_badge: str = Field(..., description="Badge ID of authorizing officer (e.g. BADGE-DCP-402)")
    authorizer_name: str = Field(..., description="Name of authorizing officer")
    authorizer_role: str = Field("Commanding Officer", description="Role / Designation")
    decision: str = Field("approve", description="approve | reject")
    reviewer_notes: Optional[str] = Field(None)


class EstimateAudienceRequest(BaseModel):
    targeting_type: str = Field("service_area", description="service_area | custom_perimeter")
    service_area_id: Optional[str] = Field(None)
    center_lat: Optional[float] = Field(None)
    center_lng: Optional[float] = Field(None)
    radius_km: Optional[float] = Field(None)


class EvidenceCreateRequest(BaseModel):
    incident_id: str
    file_name: str
    file_type: str = Field(..., description="document | image | audio | video | operational_note")
    file_size_kb: int
    content_hash: str  # SHA-256 for cryptographic integrity verification
    sensitivity_level: str = Field("restricted", description="public | internal | restricted | confidential")
    notes: Optional[str] = None


class EvidenceAccessAudit(BaseModel):
    timestamp: str
    user_id: str
    user_role: str
    action: str  # "UPLOAD" | "VIEW" | "DOWNLOAD" | "EXPORT"


class EvidenceResponse(BaseModel):
    evidence_id: str
    incident_id: str
    file_name: str
    file_type: str
    file_size_kb: int
    content_hash: str
    sensitivity_level: str
    version: int = 1
    notes: Optional[str] = None
    created_at: str
    access_history: List[EvidenceAccessAudit] = Field(default_factory=list)


class EvidenceExportRequest(BaseModel):
    evidence_ids: List[str]
    export_reason: str = Field(..., description="legal_review | formal_audit | court_subpoena")


class AdvisoryResponse(BaseModel):
    id: str
    title: str
    description: str
    severity: str
    affected_location: str
    target_audience: str
    template_type: Optional[str] = None
    status: str = "draft"
    created_at: str
    updated_at: str
    source: Optional[str] = "Cyber Public Safety Command, New Delhi"
    issued_at: Optional[str] = None
    expires_at: Optional[str] = None
    is_expired: bool = False
    targeting: PerimeterTargeting = Field(default_factory=PerimeterTargeting)
    channels: ChannelConfig = Field(default_factory=ChannelConfig)
    dual_auth: DualAuthorization = Field(default_factory=DualAuthorization)
    delivery_status: Dict[str, int] = Field(
        default_factory=lambda: {"sent": 0, "pending": 0, "failed": 0}
    )
    telemetry: DeliveryTelemetry = Field(default_factory=DeliveryTelemetry)
    audit_trail: List[Dict[str, Any]] = Field(default_factory=list)


# ============================================================
# PUBLIC INCIDENT ADVISORY SUBSCRIPTIONS & PREFERENCES (ISSUE 43)
# ============================================================

class AdvisorySubscriptionCreate(BaseModel):
    email: EmailStr = Field(..., description="Citizen email address for advisory bulletins")
    areas: List[str] = Field(default_factory=lambda: ["All"], description="Selected districts, regions, or service areas")
    topics: List[str] = Field(default_factory=lambda: ["All"], description="Selected alert categories or topics")
    channels: List[str] = Field(default_factory=lambda: ["email", "in_app"], description="Delivery channels: email, in_app")
    consent_given: bool = Field(..., description="Explicit consent to receive verified law enforcement public safety alerts")


class AdvisoryPreferenceUpdate(BaseModel):
    areas: Optional[List[str]] = Field(None, description="Updated subscribed areas or districts")
    topics: Optional[List[str]] = Field(None, description="Updated subscribed topics")
    channels: Optional[List[str]] = Field(None, description="Updated delivery channels")
    is_active: Optional[bool] = Field(None, description="Subscription active state (False to unsubscribe)")


class AdvisorySubscriptionResponse(BaseModel):
    id: str
    email: str
    areas: List[str]
    topics: List[str]
    channels: List[str]
    is_active: bool
    consent_given: bool
    consent_timestamp: str
    management_token: str
    created_at: str
    updated_at: str
    unsubscribed_at: Optional[str] = None


class PublicSubscriberSummary(BaseModel):
    total_active_subscribers: int
    total_unsubscribed: int
    by_channel: Dict[str, int]
    by_area: Dict[str, int]
    by_topic: Dict[str, int]


class AdvisoryNotificationDispatchRecord(BaseModel):
    notification_id: str
    advisory_id: str
    subscription_id: str
    recipient_email: str
    recipient_masked_email: str
    channel: str
    delivery_status: str  # "delivered", "duplicate_suppressed", "failed", "unsubscribed_suppressed"
    idempotency_key: str
    subject: str
    body_text: str
    body_html: str
    source: str
    issued_at: str
    expires_at: str
    unsubscribe_link: str
    preference_management_link: str
    dispatched_at: str
    attempt_count: int = 1
    error: Optional[str] = None


class AdvisoryDispatchSummary(BaseModel):
    advisory_id: str
    advisory_title: str
    status: str
    source: str
    issued_at: Optional[str]
    expires_at: Optional[str]
    is_expired: bool
    eligible_subscribers_count: int
    sent_count: int
    duplicate_prevented_count: int
    suppressed_count: int
    dispatches: List[AdvisoryNotificationDispatchRecord]


class InAppAdvisoryFeedItem(BaseModel):
    advisory_id: str
    title: str
    description: str
    severity: str
    affected_location: str
    service_area_id: Optional[str] = None
    target_audience: str
    template_type: Optional[str] = None
    source: str
    status: str
    issued_at: str
    expires_at: str
    is_expired: bool
    action_checklist: List[str] = Field(default_factory=list)


# ---------- Automated Chain of Custody & Evidence Vault ----------

class RFC3161Token(BaseModel):
    serial_number: str
    timestamp: Optional[int] = None
    tsa_authority: str
    policy_oid: Optional[str] = None
    hash_algorithm: Optional[str] = None
    signature: Optional[str] = None
    timestamp_iso: Optional[str] = None
    digest_algorithm: Optional[str] = None
    digest_value: Optional[str] = None
    der_token_b64: Optional[str] = None
    certificate_serial: Optional[str] = None
    certificate_thumbprint_sha256: Optional[str] = None
    certificate_chain: Optional[list[str]] = None
    is_hardware_tsa: Optional[bool] = True
    is_offline_fallback: Optional[bool] = False
    fallback_ed25519_signature: Optional[str] = None
    fallback_officer_station_key: Optional[str] = None
    queued_for_tsa_uplink: Optional[bool] = False
    verification_status: Optional[str] = "VERIFIED_VALID"
    clock_drift_ms: Optional[float] = None

    @model_validator(mode="before")
    @classmethod
    def support_legacy_timestamp_tokens(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        data = dict(value)
        if data.get("timestamp") is None and data.get("timestamp_iso"):
            timestamp = datetime.fromisoformat(
                str(data["timestamp_iso"]).replace("Z", "+00:00")
            )
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)
            data["timestamp"] = int(timestamp.timestamp() * 1000)
        if data.get("hash_algorithm") is None:
            data["hash_algorithm"] = data.get("digest_algorithm")
        return data


class CustodialLogEntry(BaseModel):
    log_id: str
    timestamp: int
    action: str
    officer_badge_id: str
    officer_name: str
    client_ip: str
    previous_hash: str
    entry_hash: str
    details: str

    @model_validator(mode="before")
    @classmethod
    def support_legacy_integrity_hash(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        data = dict(value)
        if data.get("entry_hash") is None:
            data["entry_hash"] = data.get("integrity_hash")
        return data


class EvidenceItem(BaseModel):
    id: str
    case_number: str
    case_id: Optional[str] = None
    incident_id: Optional[str] = None
    title: str
    file_name: str
    mime_type: str = "application/octet-stream"
    file_size_bytes: int
    sha256_fingerprint: str
    sha256_hash: Optional[str] = None
    rfc3161_token: RFC3161Token
    ingested_at: int
    ingested_by_badge: str
    ingested_by: Optional[str] = None
    crime_category: str
    category: Optional[str] = None
    description: str = ""
    evidence_type: str = "document"
    source: Optional[str] = None
    statutory_retention_years: int
    retention_expiration_at: int
    retention_days: Optional[int] = None
    retention_until: Optional[int] = None
    legal_hold: bool = False
    legal_hold_reason: Optional[str] = None
    legal_hold_by_badge: Optional[str] = None
    legal_hold_at: Optional[int] = None
    status: str = "sealed"
    custodial_status: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    custodial_ledger: list[CustodialLogEntry] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def support_legacy_evidence_items(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        data = dict(value)
        data.setdefault("case_number", data.get("case_id"))
        data.setdefault("case_id", data.get("case_number"))
        if not data.get("mime_type"):
            data["mime_type"] = (
                guess_type(data.get("file_name", ""))[0]
                or "application/octet-stream"
            )
        data.setdefault("sha256_fingerprint", data.get("sha256_hash"))
        data.setdefault("sha256_hash", data.get("sha256_fingerprint"))
        data.setdefault("ingested_by_badge", data.get("ingested_by"))
        data.setdefault("ingested_by", data.get("ingested_by_badge"))
        data.setdefault("crime_category", data.get("category"))
        data.setdefault("category", data.get("crime_category"))
        data.setdefault("retention_expiration_at", data.get("retention_until"))
        data.setdefault("retention_until", data.get("retention_expiration_at"))
        if data.get("statutory_retention_years") is None:
            retention_days = data.get("retention_days")
            if retention_days is not None:
                data["statutory_retention_years"] = math.ceil(
                    retention_days / 365
                )
        return data


class EvidenceIngestRequest(BaseModel):
    case_number: Optional[str] = None
    case_id: Optional[str] = None
    incident_id: Optional[str] = None
    title: str
    file_name: str
    mime_type: str = "application/octet-stream"
    raw_payload_content: Optional[str] = None
    raw_content: Optional[str] = None
    sha256_hash: Optional[str] = None
    sha256_fingerprint: Optional[str] = None
    officer_badge_id: str = "OFFICER"
    officer_name: str = "Officer"
    client_ip: str = "127.0.0.1"
    crime_category: Optional[str] = "digital_arrest"
    category: Optional[str] = None
    evidence_type: Optional[str] = "document"
    source: Optional[str] = "citizen_report"
    legal_hold: bool = False
    legal_hold_reason: Optional[str] = None
    tags: list[str] = Field(default_factory=list)
    notes: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class CustodialActionRequest(BaseModel):
    action: str
    officer_badge_id: str
    officer_name: str
    client_ip: str = "127.0.0.1"
    details: str


class LegalHoldToggleRequest(BaseModel):
    legal_hold: bool
    reason: str
    officer_badge_id: str
    officer_name: str = "Authorizing Officer"


class ForensicExportBundle(BaseModel):
    bundle_id: str
    evidence_id: Optional[str] = None
    case_number: str
    generated_at: int
    master_sha256: str
    manifest_signature: Optional[str] = None
    court_admissible_certification: str
    retention_status: dict[str, Any] = Field(default_factory=dict)
    custodial_trail: list[CustodialLogEntry]
    raw_artifact_ref: Optional[str] = None
    case_id: Optional[str] = None
    generated_by: Optional[str] = None
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    manifest_sha256: Optional[str] = None
    custodial_chain: list[CustodialLogEntry] = Field(default_factory=list)
    tamper_verification_passed: Optional[bool] = None
    attestation_statement: Optional[str] = None
    export_format: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def support_legacy_export_bundles(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        data = dict(value)
        data.setdefault("case_number", data.get("case_id"))
        data.setdefault("case_id", data.get("case_number"))
        data.setdefault("master_sha256", data.get("manifest_sha256"))
        data.setdefault("manifest_sha256", data.get("master_sha256"))
        data.setdefault(
            "court_admissible_certification",
            data.get("attestation_statement"),
        )
        data.setdefault("attestation_statement", data.get("court_admissible_certification"))
        data.setdefault("custodial_trail", data.get("custodial_chain", []))
        data.setdefault("custodial_chain", data.get("custodial_trail", []))
        if not data.get("retention_status"):
            data["retention_status"] = {
                "items": [
                    {
                        "evidence_id": item.get("id"),
                        "legal_hold": item.get("legal_hold", False),
                        "retention_until": item.get("retention_until"),
                    }
                    for item in data.get("evidence_items", [])
                    if isinstance(item, dict)
                ]
            }
        return data


# ---------- Secure Evidence Upload Links ----------

class CreateUploadLinkRequest(BaseModel):
    report_id: str = Field(..., description="Target citizen report or case number")
    incident_id: Optional[str] = None
    title: str = Field(..., description="Title/purpose of requested evidence")
    description: Optional[str] = None
    allowed_file_types: list[str] = Field(
        default_factory=lambda: [
            "application/pdf",
            "image/png",
            "image/jpeg",
            "audio/mpeg",
            "audio/wav",
            "video/mp4",
        ],
        description="Permitted MIME types"
    )
    max_file_size_bytes: int = Field(default=25 * 1024 * 1024, description="Max upload size in bytes (default 25MB)")
    expiry_minutes: int = Field(default=60, description="Lifetime in minutes (default 60 mins)")
    requires_passcode: bool = Field(default=False, description="Whether additional passcode verification is required")
    passcode: Optional[str] = Field(default=None, description="Optional passcode required to complete upload")
    created_by_badge: str = Field(default="OFF-DESK-01", description="Authorizing officer badge")
    officer_name: str = Field(default="Investigating Officer", description="Authorizing officer name")
    recipient_email: Optional[str] = Field(default=None, description="Citizen email")
    recipient_phone: Optional[str] = Field(default=None, description="Citizen phone/SMS destination")


class RevokeUploadLinkRequest(BaseModel):
    revoked_by_badge: str = Field(..., description="Officer badge revoking the link")
    officer_name: str = Field(default="Officer", description="Officer name")
    revocation_reason: str = Field(..., description="Reason for invalidating/revoking link")


class UploadEvidenceViaLinkRequest(BaseModel):
    token: str = Field(..., description="Secure upload token")
    passcode: Optional[str] = Field(default=None, description="Passcode if verification was enabled")
    file_name: str
    mime_type: str
    raw_payload_content: str = Field(..., description="File content or base64 stream")
    sha256_hash: Optional[str] = None
    sha256_fingerprint: Optional[str] = None
    file_size_bytes: Optional[int] = None
    uploader_name: Optional[str] = "Citizen Complainant"
    uploader_notes: Optional[str] = None
    client_ip: str = "127.0.0.1"
    user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"


class UploadReceipt(BaseModel):
    receipt_id: str
    link_id: str
    report_id: str
    evidence_id: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    sha256_fingerprint: str
    rfc3161_serial: str
    uploaded_at: int
    client_ip: str
    vault_status: str = "ingested_and_sealed"
    verification_token: str


class SecureUploadLink(BaseModel):
    link_id: str
    token: str
    upload_url: str
    report_id: str
    incident_id: Optional[str] = None
    title: str
    description: Optional[str] = None
    allowed_file_types: list[str]
    max_file_size_bytes: int
    created_at: int
    expires_at: int
    is_expired: bool
    status: Literal["active", "completed", "expired", "revoked"] = "active"
    requires_passcode: bool = False
    passcode_hint: Optional[str] = None
    created_by_badge: str
    officer_name: str
    recipient_email: Optional[str] = None
    recipient_phone: Optional[str] = None
    revoked_at: Optional[int] = None
    revoked_by_badge: Optional[str] = None
    revocation_reason: Optional[str] = None
    completed_at: Optional[int] = None
    evidence_id: Optional[str] = None
    receipt: Optional[UploadReceipt] = None


class UploadLinkValidationResponse(BaseModel):
    valid: bool
    link_id: Optional[str] = None
    report_id: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    allowed_file_types: list[str] = Field(default_factory=list)
    max_file_size_bytes: Optional[int] = None
    expires_at: Optional[int] = None
    requires_passcode: bool = False
    status: str
    error: Optional[str] = None


# ---------- Jurisdiction & Zone Configuration ----------

JurisdictionStatus = Literal["active", "draft", "under_review", "archived"]
ServiceAreaStatus = Literal["active", "maintenance", "inactive"]
RiskLevel = Literal["critical", "high", "moderate", "low"]
ImpactLevel = Literal["standard", "high"]
ChangeReviewStatus = Literal["pending", "approved", "rejected"]


class Jurisdiction(BaseModel):
    id: str = Field(..., description="Unique jurisdiction ID, e.g. JUR-DELHI-METRO")
    name: str = Field(..., description="Jurisdiction title / authority")
    code: str = Field(..., description="Administrative code, e.g. DL-CYBER")
    status: JurisdictionStatus = "active"
    headquarters: str = Field(..., description="Headquarters location / precinct")
    contact_officer: str = Field(..., description="Lead commander or contact code")
    region_scope: list[str] = Field(default_factory=list, description="Associated KshemOS operational zones")
    description: Optional[str] = None
    created_at: int = Field(..., description="Epoch milliseconds")
    updated_at: int = Field(..., description="Epoch milliseconds")
    version: int = 1


class ServiceArea(BaseModel):
    id: str = Field(..., description="Unique service area ID, e.g. SA-NORTH-01")
    jurisdiction_id: str = Field(..., description="Parent jurisdiction ID")
    name: str = Field(..., description="Service area name")
    region: str = Field(..., description="Operational region (North/South/East/West/Central Zone)")
    primary_station: str = Field(..., description="Dispatch desk or station name")
    boundary_type: Literal["circle", "polygon"] = "circle"
    center_lat: Optional[float] = None
    center_lng: Optional[float] = None
    radius_km: Optional[float] = None
    polygon_coordinates: Optional[list[dict[str, float]]] = None
    authorized_units: list[str] = Field(default_factory=list, description="Authorized officer codes")
    capacity_limit_points: int = 24
    risk_level: RiskLevel = "moderate"
    status: ServiceAreaStatus = "active"
    version: int = 1
    updated_at: int = Field(..., description="Epoch milliseconds")


class DispatchRule(BaseModel):
    id: str = Field(..., description="Unique rule ID, e.g. DISP-RULE-01")
    name: str = Field(..., description="Rule description")
    jurisdiction_id: str
    service_area_id: str
    categories: list[str] = Field(default_factory=list, description="Incident categories or ['*'] for all")
    min_severity: Literal["low", "medium", "high", "critical"] = "low"
    target_desk: str = Field(..., description="Target desk or default assigned officer code")
    overflow_service_area_id: Optional[str] = Field(None, description="Redirect destination if primary desk overloaded")
    priority: int = 1
    enabled: bool = True
    updated_at: int = Field(..., description="Epoch milliseconds")


class BoundaryValidationResult(BaseModel):
    is_valid: bool
    impact_level: ImpactLevel
    warnings: list[str] = Field(default_factory=list)
    affected_active_incidents: int = 0
    coverage_gap_detected: bool = False
    overlap_conflicts: list[str] = Field(default_factory=list)
    requires_review: bool = False


class ChangeProposal(BaseModel):
    id: str
    entity_type: Literal["jurisdiction", "service_area", "dispatch_rule"]
    entity_id: str
    proposed_by: str
    change_summary: str
    impact_level: ImpactLevel
    status: ChangeReviewStatus = "pending"
    validation: BoundaryValidationResult
    proposed_payload: dict[str, Any]
    original_payload: Optional[dict[str, Any]] = None
    created_at: int
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[int] = None
    reviewer_notes: Optional[str] = None


class ChangeReviewAction(BaseModel):
    reviewer_code: str
    decision: Literal["approved", "rejected"]
    reviewer_notes: str


class ConfigSnapshot(BaseModel):
    snapshot_id: str
    version: int
    timestamp: int
    author: str
    change_summary: str
    impact_level: ImpactLevel
    jurisdictions: list[Jurisdiction]
    service_areas: list[ServiceArea]
    dispatch_rules: list[DispatchRule]


# ---------- Automated Inter-State Cybercrime Zero-FIR (Section 173 BNSS) ----------

class LocationCoordinates(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None
    city: Optional[str] = None
    state: str
    pincode: Optional[str] = None
    address: Optional[str] = None


class SuspectCellTowerLocation(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None
    tower_id: Optional[str] = None
    telecom_circle: str
    district: Optional[str] = None
    state: str


class StateNodalCyberStation(BaseModel):
    station_name: str
    state: str
    nodal_officer: str
    email: str
    phone: str
    address: str
    court_jurisdiction: str
    station_code: str


class SpatialJurisdictionRequest(BaseModel):
    victim_location: LocationCoordinates
    beneficiary_ifsc: str
    suspect_cell_tower: Optional[SuspectCellTowerLocation] = None
    suspect_ip: Optional[str] = None
    incident_id: Optional[str] = None


class SpatialJurisdictionResponse(BaseModel):
    is_cross_border_interstate: bool
    victim_reporting_jurisdiction: StateNodalCyberStation
    beneficiary_bank_jurisdiction: StateNodalCyberStation
    suspect_telecom_jurisdiction: Optional[StateNodalCyberStation] = None
    target_transfer_jurisdiction: StateNodalCyberStation
    jurisdictional_conflict_status: str
    statutory_mandate: str
    recommended_action: str


class UtrTransactionItem(BaseModel):
    utr_number: str
    amount_inr: float
    timestamp_ist: str
    remitter_account: Optional[str] = None
    beneficiary_ifsc: str
    beneficiary_account: str
    beneficiary_bank_name: Optional[str] = None


class EvidenceHashItem(BaseModel):
    item_id: str
    file_name: str
    evidence_type: str
    sha256_hash: str
    file_size_bytes: int
    seizure_timestamp: str
    verification_status: str = "VERIFIED_VALID"


class ZeroFirDossierRequest(BaseModel):
    incident_id: Optional[str] = None
    reporting_officer_badge: str = Field(default="IO-CYBER-88", description="Investigating officer badge ID")
    reporting_officer_name: str = Field(default="Inspector Rajesh Kumar", description="Investigating officer name")
    reporting_officer_rank: str = Field(default="Inspector of Police", description="Officer rank (>= Inspector per Sec 78 IT Act)")
    originating_station_code: str = Field(default="DL-IFSO-01", description="Originating police station code")
    victim_name: str
    victim_phone: str
    victim_email: Optional[str] = None
    victim_location: LocationCoordinates
    complaint_narrative: str
    bns_sections: List[str] = Field(default_factory=lambda: ["Section 318(4) BNS", "Section 319(2) BNS", "Section 336(3) BNS"])
    it_act_sections: List[str] = Field(default_factory=lambda: ["Section 66C IT Act", "Section 66D IT Act", "Section 78 IT Act"])
    financial_transactions: List[UtrTransactionItem] = Field(default_factory=list)
    digital_evidence_hashes: List[EvidenceHashItem] = Field(default_factory=list)
    suspect_phone_numbers: List[str] = Field(default_factory=list)
    suspect_cell_tower: Optional[SuspectCellTowerLocation] = None
    suspect_ip_addresses: List[str] = Field(default_factory=list)
    suspect_telegram_handles: List[str] = Field(default_factory=list)
    suspect_crypto_wallets: List[str] = Field(default_factory=list)
    target_state_override: Optional[str] = None


class ZeroFirDossierResponse(BaseModel):
    zero_fir_number: str
    registration_timestamp_ist: str
    statutory_citation: str
    originating_police_station: StateNodalCyberStation
    transferred_to_police_station: StateNodalCyberStation
    victim_name_redacted: str
    total_disputed_amount_inr: float
    sections_invoked: List[str]
    evidence_count: int
    sha256_dossier_seal: str
    pdf_base64: str
    pdf_download_url: str
    status: str = "REGISTERED_PENDING_TRANSFER"


class InterStateRequisitionRequest(BaseModel):
    zero_fir_number: str
    incident_id: Optional[str] = None
    originating_station_code: str = Field(default="DL-IFSO-01")
    target_state: str
    investigating_officer_name: str = Field(default="Inspector Rajesh Kumar")
    investigating_officer_badge: str = Field(default="IO-CYBER-88")
    investigating_officer_rank: str = Field(default="Inspector of Police")
    required_actions: List[str] = Field(default_factory=lambda: [
        "Freeze beneficiary mule accounts under Section 106 BNSS / Section 102 CrPC",
        "Requisition bank KYC & branch CCTV footage under Section 94 BNSS",
        "Requisition CDR & subscriber identity data from local telecom service provider under Section 79 IT Act",
        "Physical verification and search of suspect mule operator premises"
    ])
    beneficiary_accounts: List[str] = Field(default_factory=list)
    beneficiary_ifsc: Optional[str] = None
    suspect_numbers: List[str] = Field(default_factory=list)
    urgency_level: Literal["IMMEDIATE_ASSET_FLIGHT_RISK", "HIGH_PRIORITY", "ROUTINE"] = "IMMEDIATE_ASSET_FLIGHT_RISK"
    additional_notes: Optional[str] = None


class InterStateRequisitionResponse(BaseModel):
    requisition_id: str
    zero_fir_number: str
    statutory_reference: str
    originating_station: StateNodalCyberStation
    target_nodal_station: StateNodalCyberStation
    dispatched_timestamp_ist: str
    urgency_level: str
    transmission_token: str
    sha256_requisition_seal: str
    pdf_base64: str
    pdf_download_url: str
    status: str = "DISPATCHED_TO_NODAL_CYBER_DESK"


# ---------- Cross-Jurisdiction Mutual Aid & Dynamic Resource Rebalancing ----------

MutualAidTriggerType = Literal["automatic_threshold", "commander_manual"]
MutualAidStatus = Literal["active", "partially_fulfilled", "fulfilled", "de_escalated", "revoked"]
DelegationStatus = Literal["active", "expired", "revoked"]
JointTaskforceStatus = Literal["active", "standby", "disbanded"]


class MutualAidDeclaration(BaseModel):
    id: str
    requesting_jurisdiction_id: str
    service_area_id: str
    region: str
    declared_by: str
    trigger_type: MutualAidTriggerType
    workload_points: float
    capacity_limit_points: float
    workload_ratio: float
    target_neighbor_jurisdictions: list[str] = Field(default_factory=list)
    requested_units_count: int = 2
    status: MutualAidStatus = "active"
    declared_at: int
    deescalated_at: Optional[int] = None
    notes: Optional[str] = None


class DeclareMutualAidRequest(BaseModel):
    service_area_id: str
    declared_by: str = "COMMANDING_OFFICER"
    requested_units_count: int = 2
    target_neighbor_jurisdictions: Optional[list[str]] = None
    notes: Optional[str] = None


class GuestUnitDelegation(BaseModel):
    delegation_id: str
    declaration_id: Optional[str] = None
    guest_officer_id: str
    home_jurisdiction_id: str
    home_service_area_id: str
    borrowing_jurisdiction_id: str
    borrowing_service_area_id: str
    target_region: str
    authorized_by: str
    authorized_at: int
    valid_from: int
    valid_until: int
    permissions: list[str] = Field(default_factory=lambda: ["triage", "respond", "log_action", "reassign"])
    status: DelegationStatus = "active"
    revocation_reason: Optional[str] = None
    revoked_at: Optional[int] = None
    revoked_by: Optional[str] = None


class DelegateGuestUnitRequest(BaseModel):
    guest_officer_id: str
    home_jurisdiction_id: str
    borrowing_jurisdiction_id: str
    target_service_area_id: str
    authorized_by: str = "COMMANDING_OFFICER"
    duration_hours: float = 8.0
    permissions: list[str] = Field(default_factory=lambda: ["triage", "respond", "log_action", "reassign"])
    declaration_id: Optional[str] = None
    notes: Optional[str] = None


class RevokeGuestUnitRequest(BaseModel):
    revoked_by: str = "COMMANDING_OFFICER"
    reason: str = "Manual command revocation"


class JointTaskforce(BaseModel):
    id: str
    name: str
    lead_jurisdiction_id: str
    participating_jurisdiction_ids: list[str]
    monitored_regions: list[str]
    active_taskforce_officers: list[str]
    target_syndicate_tags: list[str]
    status: JointTaskforceStatus = "active"
    created_at: int
    created_by: str
    notes: Optional[str] = None


class CreateJointTaskforceRequest(BaseModel):
    name: str
    lead_jurisdiction_id: str
    participating_jurisdiction_ids: list[str]
    monitored_regions: list[str]
    active_taskforce_officers: list[str]
    target_syndicate_tags: list[str] = Field(default_factory=lambda: ["digital_arrest", "mule_network"])
    created_by: str = "COMMANDING_OFFICER"
    notes: Optional[str] = None


class GuestActionAuditEntry(BaseModel):
    id: str
    delegation_id: str
    guest_officer_id: str
    home_jurisdiction_id: str
    borrowed_jurisdiction_id: str
    incident_id: str
    action_type: Literal["triage", "status_change", "severity_override", "assignment", "evidence_tag", "note_added"]
    details: str
    timestamp: int


class LogGuestActionRequest(BaseModel):
    guest_officer_id: str
    incident_id: str
    action_type: Literal["triage", "status_change", "severity_override", "assignment", "evidence_tag", "note_added"]
    details: str


class SectorCapacityAnalysis(BaseModel):
    service_area_id: str
    service_area_name: str
    region: str
    jurisdiction_id: str
    capacity_limit_points: float
    workload_points: float
    workload_ratio: float
    active_incidents_count: int
    is_overloaded_150: bool
    has_surplus_capacity: bool
    guest_units_count: int


class RebalanceRecommendation(BaseModel):
    recommendation_id: str
    overloaded_service_area_id: str
    overloaded_region: str
    donor_jurisdiction_id: str
    donor_service_area_id: str
    recommended_units: int
    projected_workload_ratio_after: float
    rationales: list[str]


class RebalanceEvaluationResponse(BaseModel):
    timestamp: int
    sectors: list[SectorCapacityAnalysis]
    overloaded_sectors_count: int
    active_declarations_count: int
    active_guest_delegations_count: int
    recommendations: list[RebalanceRecommendation]
    auto_declarations_triggered: list[MutualAidDeclaration]


# ---------- Multilingual Speech Recognition & Regional-Language Confidence ----------

ASRProviderType = Literal["bhashini", "whisper_local", "browser_speech", "mock_adapter"]
# ---------- Consent-Based Live Scam-Call Transcription & Risk Alerts ----------

class LiveCallConsent(BaseModel):
    user_acknowledged: bool = Field(..., description="User explicitly acknowledged call safety monitoring")
    mic_permission_granted: bool = Field(..., description="User granted live microphone audio stream access")
    data_processing_accepted: bool = Field(..., description="User consented to real-time risk scoring and transcription")
    no_auto_record_acknowledged: bool = Field(..., description="User acknowledged zero automatic recording policy")
    timestamp: int = Field(..., description="Epoch millisecond timestamp when consent was granted")

class WordConfidence(BaseModel):
    word: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    start_ms: Optional[int] = None
    end_ms: Optional[int] = None
    language: Optional[str] = "hi"
    is_low_confidence: bool = False
    alternatives: list[str] = Field(default_factory=list)

class SuspiciousPhrase(BaseModel):
    phrase: str
    category: Literal["threat", "urgency", "secrecy", "payment", "coercion"]
    severity_weight: float
    context_snippet: Optional[str] = None

class CodeSwitchSegment(BaseModel):
    text: str
    language: str
    confidence: float = 1.0


class WordCorrection(BaseModel):
    word_index: int
    original_word: str
    corrected_word: str
    corrected_by: str = "citizen"
    timestamp: int


class SpeechTurn(BaseModel):
    turn_id: str
    speaker: Literal["caller", "citizen", "system"] = "caller"
    timestamp_ms: int
    original_text: str
    corrected_text: str
    words: list[WordConfidence] = Field(default_factory=list)
    corrections: list[WordCorrection] = Field(default_factory=list)
    is_citizen_corrected: bool = False
    detected_language: str = "hi"
    language_confidence: float = 0.95
    code_switch_segments: list[CodeSwitchSegment] = Field(default_factory=list)
    average_confidence: float = 1.0
    provider: str = "bhashini"


class ASRProviderInfo(BaseModel):
    id: str
    name: str
    description: str
    supported_languages: list[str]
    supports_code_switching: bool
    is_local: bool


class ASRTranscribeRequest(BaseModel):
    provider: ASRProviderType = "bhashini"
    sample_id: Optional[str] = None
    text_input: Optional[str] = None
    audio_payload: Optional[str] = None
    target_language: str = "hi"
    speaker: Literal["caller", "citizen", "system"] = "caller"
    enable_code_switching: bool = True
    confidence_threshold: float = 0.70


class ASRCorrectionRequest(BaseModel):
    turn_id: str
    word_corrections: list[WordCorrection] = Field(default_factory=list)
    full_corrected_text: Optional[str] = None


class MultilingualScamAnalyzeRequest(BaseModel):
    turn_id: Optional[str] = None
    text_to_analyze: str
    original_asr_text: str
    language: str = "hi"
    caller_claims_to_be: Optional[str] = None


class MultilingualScamAnalyzeResponse(BaseModel):
    risk_score: float
    risk_band: str
    analyzed_text: str
    original_asr_text: str
    was_corrected: bool
    detected_language: str
    code_switch_ratio: float
    matched_patterns: list[str]
    recommendation: str
    explanation: str

class SpeechUtterance(BaseModel):
    utterance_id: str
    timestamp_ms: int
    speaker: str = "caller"
    text: str
    suspicious_phrases: list[SuspiciousPhrase] = Field(default_factory=list)
    incremental_risk: float = 0.0


class LiveCallSession(BaseModel):
    session_id: str
    status: Literal["consent_pending", "active", "paused", "stopped", "purged"] = "active"
    consent: LiveCallConsent
    started_at: int
    updated_at: int
    stopped_at: Optional[int] = None
    caller_label: Optional[str] = None
    full_transcript: str = ""
    utterances: list[SpeechUtterance] = Field(default_factory=list)
    current_risk_score: float = 0.0
    current_risk_band: Literal["low", "medium", "high", "critical"] = "low"
    detected_categories: list[str] = Field(default_factory=list)
    highlighted_phrases: list[SuspiciousPhrase] = Field(default_factory=list)
    actionable_safety_prompts: list[str] = Field(default_factory=list)
    official_helpline_recommendations: list[dict[str, str]] = Field(default_factory=list)
    tactics_breakdown: dict[str, float] = Field(default_factory=dict)


class CreateLiveCallSessionRequest(BaseModel):
    consent: LiveCallConsent
    caller_label: Optional[str] = "Incoming Suspected Call"


class IngestSpeechChunkRequest(BaseModel):
    text: str
    speaker: str = "caller"
    audio_duration_ms: Optional[int] = None
    is_final: bool = True


class LiveCallSessionActionRequest(BaseModel):
    action: Literal["pause", "resume", "stop", "purge"]


class LiveCallRiskUpdateResponse(BaseModel):
    session_id: str
    status: str
    new_utterance: Optional[SpeechUtterance] = None
    full_transcript: str
    current_risk_score: float
    current_risk_band: str
    highlighted_phrases: list[SuspiciousPhrase]
    actionable_safety_prompts: list[str]
    tactics_breakdown: dict[str, float]
    official_helpline_recommendations: list[dict[str, str]]

# ---------- AI Telephony Honeypot & Call-Pattern Triangulation ----------

class HoneypotPersona(BaseModel):
    id: str = Field(..., description="Unique persona identifier")
    name: str = Field(..., description="Persona name, e.g. Prof. Rameshwar Shastri")
    age: int
    profile: str = Field(..., description="Demographic and behavioral persona description")
    prolongation_tactic: str = Field(..., description="Specific tactic to drag out call and extract mules")
    primary_target_extraction: str = Field(..., description="Primary credentials targeted for harvesting")
    voice_profile: str = Field("elderly_male_hindi_english")


class AcousticFingerprint(BaseModel):
    ambient_cross_talk_score: float = Field(0.0, description="0.0 - 1.0 probability of call-center background chatter")
    voip_codec_jitter_ms: float = Field(0.0, description="VoIP latency and packet jitter in milliseconds")
    background_noise_profile: str = Field("Clean Audio", description="Acoustic background characterization")
    ivr_signature_match: Optional[str] = Field(None, description="Matched predictive dialer / PBX signature")
    synthetic_voice_probability: float = Field(0.0, description="Probability of deepfake or TTS voice clone")


class ScriptTriangulation(BaseModel):
    matched_syndicate_id: Optional[str] = Field(None, description="Known syndicate ID e.g. SYND-MEWAT-08")
    matched_syndicate_name: Optional[str] = Field(None, description="Name of syndicate ring")
    script_similarity_pct: float = Field(0.0, description="Script match percentage against known corpus")
    geographic_origin: Optional[str] = Field(None, description="Triangulated geographic origin or VoIP gateway")
    confidence_score: float = Field(0.0, description="Overall triangulation confidence score 0.0 - 1.0")
    matched_script_excerpts: List[str] = Field(default_factory=list)


class HarvestedMuleCredential(BaseModel):
    credential_id: str
    credential_type: str = Field(..., description="bank_account | upi_vpa | payment_url")
    value: str = Field(..., description="Account number, VPA, or URL")
    bank_or_provider: str
    beneficiary_name: Optional[str] = None
    ifsc_code: Optional[str] = None
    extracted_at: str
    confidence: float = 0.95
    freeze_status: str = Field("recommended", description="recommended | freezing_initiated | frozen | pending_review")
    freeze_warrant_id: Optional[str] = None


class HoneypotCallSession(BaseModel):
    session_id: str
    caller_phone: str
    caller_claims_to_be: str
    forwarded_by_citizen_id: Optional[str] = None
    persona: HoneypotPersona
    call_status: str = Field("active", description="active | prolonging | completed | extracted")
    call_duration_seconds: int = 0
    transcript_turns: List[Dict[str, Any]] = Field(default_factory=list)
    acoustic_fingerprint: AcousticFingerprint = Field(default_factory=AcousticFingerprint)
    script_triangulation: ScriptTriangulation = Field(default_factory=ScriptTriangulation)
    harvested_credentials: List[HarvestedMuleCredential] = Field(default_factory=list)
    freeze_recommendations: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: str
    updated_at: str


class CallForwardRequest(BaseModel):
    caller_phone: str = Field(..., description="Phone number of scam caller")
    caller_claims_to_be: str = Field(..., description="Who caller claims to be e.g. CBI Officer")
    citizen_name: Optional[str] = Field("Citizen User")
    initial_transcript: Optional[str] = Field(None)
    preferred_persona_id: Optional[str] = Field(None)


class CallTurnRequest(BaseModel):
    caller_utterance: str = Field(..., description="Incoming sentence from scam caller")


class MuleFreezeRequest(BaseModel):
    credential_id: str
    officer_badge: str = Field("OFF-CYBER-901")
    statutory_section: str = Field("Section 102 CrPC / Cyber Defense Act")
    freeze_reason: Optional[str] = Field("Harvested active beneficiary account from live honeypot extortion call.")
# ---------- Real-Time Threat Heatmap & Predictive Spatial Intelligence ----------

class FinancialPOI(BaseModel):
    id: str
    name: str
    poi_type: Literal["atm", "bank_branch", "money_exchange", "fintech_hub"]
    bank_name: str
    lat: float
    lng: float
    region: str
    vulnerability_score: float = 0.5


class SpatialIncident(BaseModel):
    id: str
    title: str
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    lat: float
    lng: float
    timestamp: int
    region: str
    nearby_poi_id: Optional[str] = None


class ThreatCluster(BaseModel):
    cluster_id: str
    name: str
    center_lat: float
    center_lng: float
    radius_meters: float
    incident_count: int
    severity_density: float
    threat_level: Literal["critical", "high", "moderate", "low"]
    primary_category: str
    surrounding_poi_count: int
    nearby_atms: list[str] = Field(default_factory=list)
    region: str
    service_area_id: Optional[str] = None


class MigrationVector(BaseModel):
    cluster_id: str
    trend: Literal["expanding", "dissipating", "migrating", "stationary"]
    heading_degrees: float
    heading_cardinal: str
    velocity_km_per_day: float
    growth_rate_pct: float
    target_service_area_id: Optional[str] = None
    target_region: Optional[str] = None
    risk_narrative: str


class PatrolDispatchRecommendation(BaseModel):
    recommendation_id: str
    cluster_id: str
    waypoint_name: str
    lat: float
    lng: float
    suggested_priority: Literal["urgent_deterrence", "preventative_check", "surveillance_stakeout"]
    assigned_team_code: str
    suggested_unit_code: Optional[str] = None
    target_infrastructure: str
    action_checklist: list[str]
    valid_duration_minutes: int = 120
    generated_at: int


class CitizenMicroAdvisoryRequest(BaseModel):
    lat: float
    lng: float
    user_identifier: Optional[str] = None


class CitizenMicroAdvisoryResponse(BaseModel):
    proximity_meters: float
    nearest_cluster_id: Optional[str] = None
    nearest_cluster_name: Optional[str] = None
    threat_level: Literal["critical", "high", "moderate", "low"]
    localized_risk_score: int
    active_incident_count_nearby: int
    migration_trend: Optional[str] = None
    safety_guidance: list[str] = Field(default_factory=list)
    nearest_safe_precinct: str
    timestamp: int


class ThreatHeatmapResponse(BaseModel):
    timestamp: int
    clusters: list[ThreatCluster]
    migration_vectors: list[MigrationVector]
    patrol_recommendations: list[PatrolDispatchRecommendation]
    financial_pois: list[FinancialPOI]
    total_clusters: int
    highest_threat_region: str

# ---------- Evidence-Grounded Officer Copilot ----------

class CopilotFeedbackRequest(BaseModel):
    feedback: Literal["helpful", "incorrect", "unsupported"]
    notes: Optional[str] = None
    officer_badge: str = "OFF-DUTY"


class CopilotApprovalRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    officer_badge: str
    approval_notes: Optional[str] = None


class CopilotRecommendation(BaseModel):
    rec_id: str
    action_title: str
    rationale: Optional[str] = None
    suggested_role: Optional[str] = None
    priority: Optional[str] = None
    is_consequential: Optional[bool] = None
    requires_human_approval: Optional[bool] = None
    approval_status: Optional[str] = None
    approved_by: Optional[str] = None
    approved_at: Optional[int] = None
    source_references: List[Dict[str, Any]] = Field(default_factory=list)
    officer_feedback: Optional[Literal["helpful", "incorrect", "unsupported"]] = None
    feedback_notes: Optional[str] = None
    feedback_submitted_by: Optional[str] = None
    feedback_submitted_at: Optional[int] = None


class EvidenceGroundedCopilotResponse(BaseModel):
    case_or_incident_id: str
    has_sufficient_evidence: bool
    evidence_completeness_score: float
    missing_records_summary: Optional[str] = None
    priority: str
    executive_summary: str
    confirmed_facts: List[Dict[str, Any]] = Field(default_factory=list)
    unverified_claims: List[Dict[str, Any]] = Field(default_factory=list)
    system_signals: List[Dict[str, Any]] = Field(default_factory=list)
    recommendations: List[CopilotRecommendation] = Field(default_factory=list)
    retrieved_operating_procedures: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: int
    model_version: str


# ---------- Role-Aware Incident Notifications ----------

class OfficerNotificationPreferences(BaseModel):
    email_enabled: Optional[bool] = None
    assignment_enabled: Optional[bool] = None
    reassignment_enabled: Optional[bool] = None
    escalation_enabled: Optional[bool] = None
    supervisor_review_enabled: Optional[bool] = None
    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start: Optional[str] = Field(
        None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$"
    )
    quiet_hours_end: Optional[str] = Field(
        None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$"
    )
    timezone: Optional[str] = None


class UpdateOfficerPreferencesRequest(BaseModel):
    preferences: OfficerNotificationPreferences


class OfficerDirectoryEntry(BaseModel):
    officer_id: str
    name: str
    email: str
    role: str
    jurisdiction_id: str
    regions: List[str]
    preferences: Dict[str, Any] = Field(default_factory=dict)


class SendNotificationRequest(BaseModel):
    incident_id: str
    event_type: Literal[
        "assignment", "reassignment", "escalation", "supervisor_review"
    ]
    actor_id: Optional[str] = None


class IncidentNotificationPayload(BaseModel):
    notification_id: str
    incident_id: Optional[str] = None
    event_type: str
    priority: str
    jurisdiction_id: str
    region: str
    recipient_id: str
    recipient_email: str
    recipient_role: str
    recipient_name: str
    subject: str
    body_snippet: str
    secure_dashboard_link: str
    created_at: int
    delivery_status: str
    attempts: int
    last_attempt_at: int
    error_message: Optional[str] = None
    retry_history: List[Dict[str, Any]] = Field(default_factory=list)


class NotificationAuditResponse(BaseModel):
    total: int
    delivered: int
    retrying: int
    failed: int
    suppressed: int
    notifications: List[IncidentNotificationPayload] = Field(default_factory=list)


class RetryNotificationResponse(BaseModel):
    success: bool
    notification: IncidentNotificationPayload
    message: str

# ======================================================
# DPDP ACT REDACTION & IDENTITY MASKING PIPELINE MODELS
# ======================================================

class DetectedPiiEntity(BaseModel):
    entity_type: str = Field(..., description="AADHAAR, PAN, BANK_ACCOUNT, PHONE, EMAIL, UPI_VPA")
    original_snippet: str = Field(..., description="Original raw snippet (internal only)")
    masked_value: str = Field(..., description="Redacted display value, e.g. XXXX-XXXX-1234 or ABCDE****F")
    start_index: int
    end_index: int
    pseudonym_token: str = Field(..., description="Persistent deterministic token, e.g. CITIZEN_REF_8492")


class PiiSanitizationRequest(BaseModel):
    text: Optional[str] = Field(default=None, description="Raw text containing potential citizen PII")
    object_payload: Optional[Dict[str, Any]] = Field(default=None, description="Structured dictionary/JSON containing PII")
    mask_types: Optional[List[str]] = Field(
        default=None,
        description="Specific PII categories to mask (defaults to all: AADHAAR, PAN, BANK_ACCOUNT, PHONE, EMAIL, UPI_VPA)"
    )
    tokenize_persistent: bool = Field(default=True, description="Whether to assign persistent CITIZEN_REF tokens")


class PiiSanitizationResponse(BaseModel):
    sanitized_text: Optional[str] = None
    sanitized_payload: Optional[Dict[str, Any]] = None
    detected_entities: List[DetectedPiiEntity] = Field(default_factory=list)
    redactions_count: int
    statutory_compliance: str = "Complies with Sections 4, 8 & 9 Digital Personal Data Protection Act, 2023 (DPDP Act) PII redaction standards."


class PseudonymizeFeedRequest(BaseModel):
    feed_items: List[Dict[str, Any]] = Field(..., description="List of threat intelligence or incident feed records")
    pseudonym_salt: Optional[str] = Field(default="kshemos_dpdp_master_salt", description="HMAC salt context for deterministic tokenization")


class PseudonymizeFeedResponse(BaseModel):
    sanitized_items: List[Dict[str, Any]]
    total_redactions: int
    entities_tokenized: int
    graph_topology_preserved: bool = True
    statutory_compliance: str = "DPDP Act 2023 § 8(5) Pseudonymized Threat Sharing Format"


class UnmaskRequestCreate(BaseModel):
    record_id: str = Field(..., description="Target citizen report or entity record ID")
    field_name: str = Field(default="all_pii", description="Specific field: aadhaar, pan, bank_account, or all_pii")
    case_fir_number: str = Field(..., description="Mandatory FIR or Crime Reference Number (e.g. FIR No. 142/2026)")
    legal_basis: Literal[
        "SECTION_91_CRPC",
        "SECTION_102_CRPC",
        "COURT_WARRANT_MAGISTRATE",
        "SECTION_17_DPDP_INVESTIGATION_EXEMPTION",
        "CFCFRMS_1930_EMERGENCY_FREEZE"
    ] = Field(..., description="Statutory investigative authority")
    justification: str = Field(..., min_length=15, description="Detailed investigative necessity for unmasking citizen identity")
    requester_badge_id: str = Field(default="OFF-IO-4412", description="Investigating Officer Badge ID")
    requester_name: str = Field(default="Inspector Rajesh Kumar", description="Investigating Officer Name")
    requester_role: str = Field(default="INVESTIGATOR", description="Officer role")


class UnmaskReviewAction(BaseModel):
    request_id: str = Field(..., description="Target Unmask Request ID (e.g. UNMASK-REQ-2026-001)")
    action: Literal["APPROVE", "REJECT"] = Field(..., description="Supervisory determination")
    supervisor_badge_id: str = Field(default="SUP-DCP-9901", description="Supervisory Officer Badge ID")
    supervisor_name: str = Field(default="DCP Cyber Crime Ops", description="Supervisory Officer Name")
    approval_notes: str = Field(..., min_length=10, description="Formal supervisory concurrence and court compliance review")


UnmaskApprovalRequest = UnmaskReviewAction


class UnmaskRequestRecord(BaseModel):
    request_id: str
    record_id: str
    field_name: str
    case_fir_number: str
    legal_basis: str
    justification: str
    requester_badge_id: str
    requester_name: str
    requester_role: str
    status: Literal["PENDING_SUPERVISORY_APPROVAL", "APPROVED", "REJECTED", "EXPIRED"]
    created_at: int
    reviewed_at: Optional[int] = None
    supervisor_badge_id: Optional[str] = None
    supervisor_name: Optional[str] = None
    approval_notes: Optional[str] = None
    lease_expires_at: Optional[int] = None


class UnmaskedValueResponse(BaseModel):
    request_id: str
    record_id: str
    field_name: str
    unmasked_value: str
    masked_value: str
    requester_badge_id: str
    supervisor_badge_id: str
    lease_expires_at: int
    seconds_remaining: int
    audit_transaction_id: str
    statutory_warning: str = "CONFIDENTIAL: Unmasked under statutory court exemption. Unauthorized dissemination violates Section 17 DPDP Act & BNS § 316."


class DpdpAuditLogEntry(BaseModel):
    audit_id: str
    timestamp: int
    timestamp_iso: str
    action: str
    actor_badge_id: str
    actor_role: str
    record_id: str
    legal_basis: str
    outcome: str
    details: str
    client_ip: str


# ======================================================
# SECTION 63 BSA / 65B IEA ELECTRONIC EVIDENCE AFFIDAVIT COMPILER MODELS
# ======================================================

class DeviceHardwareSignature(BaseModel):
    device_make_model: str = Field(default="KshemOS Cloud Forensic Vault Node")
    hardware_id_type: str = Field(default="SYSTEM_UUID", description="IMEI, MAC_ADDRESS, SYSTEM_UUID, SERVER_SERIAL")
    hardware_identifier: str = Field(default="550e8400-e29b-41d4-a716-446655440000")
    operating_system: str = Field(default="Linux 6.8.0-45-generic x86_64")
    acquisition_software: str = Field(default="KshemOS Cryptographic Custody Ingestion Agent v2.4.0 (FIPS-140-3)")
    storage_media_type: str = Field(default="Encrypted NVMe Block Volume (AES-256-XTS)")


class NtpSynchronizationRecord(BaseModel):
    ntp_server_host: str = Field(default="time.nplindia.org", description="CSIR-National Physical Laboratory India Primary Reference")
    stratum_level: int = Field(default=1, description="NTP stratum (Stratum 1 atomic/GPS primary reference)")
    is_synchronized: bool = Field(default=True)
    clock_offset_ms: float = Field(default=0.342, description="Clock offset in milliseconds against UTC(NPLI)")
    jitter_ms: float = Field(default=0.084, description="Packet jitter in milliseconds")
    round_trip_delay_ms: float = Field(default=1.25, description="Network round-trip delay in ms")
    last_sync_timestamp: str = Field(default="2026-11-09T10:40:00.000Z")
    leap_indicator: int = Field(default=0, description="0=no warning, 1=last minute has 61 seconds")
    reference_clock_id: str = Field(default="NPLI-GPS", description="National Physical Laboratory Primary GPS Clock")
    statutory_compliance: str = Field(
        default="Complies with Section 63(2)(a) BSA 2023 & Rule 419A Indian Telegraph Rules temporal precision standards (<5.0ms forensic tolerance)"
    )


class SignatoryDeclaration(BaseModel):
    signatory_role: Literal["SYSTEM_IN_CHARGE", "INVESTIGATING_OFFICER", "FORENSIC_EXPERT"]
    officer_name: str
    designation: str
    badge_id: str
    organization: str
    declaration_text: str
    fir_number: Optional[str] = None
    police_station: Optional[str] = None
    court_name: Optional[str] = None
    esign_status: Literal["PENDING_SIGNATURE", "DSC_TOKEN_AFFIXED", "AADHAAR_ESIGN_VERIFIED", "EXEMPT_MANUAL_SEAL"] = "PENDING_SIGNATURE"
    esign_placeholder: str
    signed_at: Optional[str] = None


class AffidavitArtifactExhibit(BaseModel):
    exhibit_number: str
    evidence_id: str
    title: str
    file_name: str
    file_size_bytes: int
    mime_type: str
    sha256_hash: str
    genesis_hash: str
    ingested_at: int
    ingested_at_iso: str
    hardware_signature: DeviceHardwareSignature
    rfc3161_token_serial: str
    chain_of_custody_verified: bool
    custodial_transactions_count: int


class Section63AffidavitRequest(BaseModel):
    case_id: str = Field(..., description="Target Case or Incident ID (e.g. CASE-2026-DELHI-01)")
    evidence_ids: Optional[List[str]] = Field(default=None, description="Specific evidence IDs to include. If omitted, includes all case exhibits.")
    investigating_officer: Optional[Dict[str, Any]] = Field(default=None, description="Investigating Officer (IO) details")
    system_incharge: Optional[Dict[str, Any]] = Field(default=None, description="System In-Charge / Technical Custodian details")
    court_name: Optional[str] = Field(default=None, description="Jurisdictional Magistrate or Sessions Court")
    fir_crime_number: Optional[str] = Field(default=None, description="FIR / Crime Number and Police Station")
    affix_digital_signature: bool = Field(default=False, description="Whether to simulate affixing DSC / Aadhaar eSign")


class Section63AffidavitResponse(BaseModel):
    affidavit_id: str
    case_id: str
    fir_crime_number: str
    court_name: str
    legal_framework: str = "Section 63 Bharatiya Sakshya Adhiniyam, 2023 (BSA) & Section 65B Indian Evidence Act, 1872 (IEA)"
    generated_at: int
    generated_at_iso: str
    status: Literal["SEALED_CRYPTOGRAPHICALLY_VALID", "COMPILATION_BLOCKED_TAMPER_DETECTED"]
    all_hash_chains_verified: bool
    tampered_artifacts_count: int = 0
    ntp_verification: NtpSynchronizationRecord
    system_incharge_declaration: SignatoryDeclaration
    investigating_officer_declaration: SignatoryDeclaration
    exhibits: List[AffidavitArtifactExhibit]
    master_manifest_sha256: str
    total_exhibits: int
    total_file_size_bytes: int
    affidavit_title: str
    court_printable_html: str
    tamper_details: Optional[Dict[str, Any]] = None


# ---------- SIM Box & Spoofed Calling Line Identification (CLI) Detection Engine ----------

class SpoofAnomalyFlag(BaseModel):
    flag_type: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    description: str
    statutory_reference: Optional[str] = None


class TelephonyRouteVerificationRequest(BaseModel):
    call_id: Optional[str] = Field(None, description="Optional telephony call identifier")
    claimed_cli: str = Field(..., description="Incoming caller ID as displayed on handset / softphone")
    claimed_entity: Optional[str] = Field(None, description="Caller's claimed organization (e.g. Mumbai Police, CBI HQ)")
    call_channel: Literal[
        "pstn_gsm", "whatsapp_voip", "skype_voip", "telegram_call", "sip_trunk", "unknown"
    ] = "sip_trunk"
    sip_headers: Optional[Dict[str, str]] = Field(default_factory=dict, description="Extracted SIP headers (From, Contact, User-Agent, PAI)")
    carrier_ingress_ip: Optional[str] = Field(None, description="Ingress gateway IP of the incoming call stream")
    audio_latency_ms: Optional[float] = Field(None, description="Round-trip audio latency measurement in milliseconds")
    packet_jitter_ms: Optional[float] = Field(None, description="VoIP / RTP packet jitter in milliseconds")
    packet_loss_pct: Optional[float] = Field(None, description="Packet loss percentage")
    recipient_circle: Optional[str] = Field("MH", description="Recipient telecom circle (e.g. DL, MH, KA)")
    officer_badge: Optional[str] = Field("OFFICER-SYS", description="Investigating officer identifier")


class TelephonyRouteVerificationResponse(BaseModel):
    verification_id: str
    call_id: str
    claimed_cli: str
    normalized_cli: str
    claimed_entity: str
    is_spoofed: bool
    spoof_confidence: float = Field(..., ge=0.0, le=1.0)
    threat_tier: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "VERIFIED_LEGITIMATE"]
    carrier_legitimacy_score: float = Field(..., ge=0.0, le=100.0)
    trai_circle_info: Dict[str, Any]
    route_telemetry: Dict[str, Any]
    anomaly_flags: List[SpoofAnomalyFlag] = Field(default_factory=list)
    warning_banner: str
    recommended_action: str
    forwarded_to_telecom_triage: bool
    ingress_point_id: Optional[str] = None
    verified_at: str


class TelecomTriageIncident(BaseModel):
    triage_id: str
    verification_id: str
    claimed_cli: str
    carrier_ingress_ip: Optional[str] = None
    ingress_country: str
    spoof_type: str
    gateway_signature: str
    status: Literal["DISPATCHED_TO_TELCO", "BLOCKED_AT_GATEWAY", "UNDER_INVESTIGATION", "RESOLVED"]
    target_agency_spoofed: str
    dot_reporting_payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str


class TelecomTriageSummary(BaseModel):
    total_calls_inspected: int
    spoofed_calls_intercepted: int
    simbox_gateways_isolated: int
    international_grey_routes_blocked: int
    high_risk_ingress_ips: List[str] = Field(default_factory=list)
    recent_dispatches: List[TelecomTriageIncident] = Field(default_factory=list)


# ---------- WhatsApp & Telegram Syndicate Group Parser and APK Triage ----------

class SyndicateChatParseRequest(BaseModel):
    raw_text: str = Field(..., description="Chat screenshot OCR text or exported chat log")
    incident_id: Optional[str] = Field(None, description="Linked citizen report or incident ID")
    source_platform: Optional[str] = Field("auto", description="Source platform: whatsapp, telegram, or auto")
    officer_badge: Optional[str] = Field("OFFICER-SYS", description="Officer ID or badge number")


class ExtractedInviteLink(BaseModel):
    platform: str
    url: str
    code: str


class ExtractedPhoneNumber(BaseModel):
    number: str
    country: str
    is_syndicate_intl: bool
    role: str  # "admin", "recruiter", "sender", "mentioned"


class ExtractedCryptoWallet(BaseModel):
    address: str
    network: str  # "BTC", "ETH", "TRON"
    standard: str  # "TRC-20", "ERC-20", "Native"


class SyndicateChatParseResponse(BaseModel):
    artifact_id: str
    incident_id: Optional[str] = None
    source_platform: str
    invite_links: List[ExtractedInviteLink] = Field(default_factory=list)
    phone_numbers: List[ExtractedPhoneNumber] = Field(default_factory=list)
    crypto_wallets: List[ExtractedCryptoWallet] = Field(default_factory=list)
    upi_ids: List[str] = Field(default_factory=list)
    apk_urls: List[str] = Field(default_factory=list)
    syndicate_keywords: List[str] = Field(default_factory=list)
    risk_score: float
    threat_band: str  # "CRITICAL", "HIGH", "MEDIUM", "LOW"
    cluster_id: Optional[str] = None
    graph_nodes_injected: int = 0
    parsed_at: str
    summary: str


class ApkAnalyzeRequest(BaseModel):
    filename: str = Field(..., description="File name of APK or mock payload")
    file_bytes_base64: Optional[str] = Field(None, description="Base64 encoded APK or package manifest")
    incident_id: Optional[str] = Field(None, description="Associated citizen incident ID")
    officer_badge: Optional[str] = Field("OFFICER-SYS", description="Submitting officer badge")


class DangerousPermission(BaseModel):
    permission: str
    risk_level: str  # "CRITICAL", "HIGH", "MEDIUM"
    category: str
    description: str


class SuspiciousServiceOrIntent(BaseModel):
    name: str
    component_type: str  # "Service", "Receiver", "Activity"
    flag_reason: str


class C2Endpoint(BaseModel):
    endpoint_type: str  # "telegram_bot", "ipv4", "domain", "dynamic_dns"
    target: str
    risk: str
    notes: Optional[str] = None


class ApkAnalyzeResponse(BaseModel):
    artifact_id: str
    incident_id: Optional[str] = None
    filename: str
    sha256: str
    sha1: str
    md5: str
    filesize_bytes: int
    package_name: str
    version_code: str
    version_name: str
    app_label: str
    is_quarantined: bool
    quarantine_path: str
    dangerous_permissions: List[DangerousPermission] = Field(default_factory=list)
    suspicious_services_intents: List[SuspiciousServiceOrIntent] = Field(default_factory=list)
    c2_endpoints: List[C2Endpoint] = Field(default_factory=list)
    malware_family: str
    overall_risk_score: float
    threat_level: str  # "CRITICAL", "HIGH", "MEDIUM", "LOW"
    analyzed_at: str
    cluster_id: Optional[str] = None
    graph_nodes_injected: int = 0
    summary: str


class LinkedIncident(BaseModel):
    incident_id: str
    shared_indicators: List[str]
    indicator_types: List[str]
    first_seen: str
    last_seen: str


class SyndicateClusterInfo(BaseModel):
    cluster_id: str
    cluster_name: str
    threat_tier: str
    indicators: Dict[str, List[str]]
    linked_incidents: List[str]
    total_nodes: int
    mule_accounts: List[str]


class SyndicateCorrelationResponse(BaseModel):
    clusters: List[SyndicateClusterInfo]
    cross_linked_incidents: List[LinkedIncident]
    total_indicators_tracked: int


class SyndicateStatsResponse(BaseModel):
    total_chats_parsed: int
    total_apks_quarantined: int
    total_syndicate_clusters: int
    total_linked_incidents: int
    high_risk_admin_numbers: int
    crypto_wallets_indexed: int
    upi_handles_indexed: int


# ---------- Inbound Telegram/WhatsApp Webhook Models ----------

class InboundWebhookPayload(BaseModel):
    platform: Optional[str] = Field("telegram", description="Source messaging gateway: telegram, whatsapp, or generic")
    sender_id: Optional[str] = Field(None, description="Sender handle, phone number, or bot id")
    sender_name: Optional[str] = Field(None, description="Sender display name")
    chat_id: Optional[str] = Field(None, description="Chat or channel identifier")
    message_text: Optional[str] = Field(None, description="Message body or forwarded text")
    raw_payload: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Raw gateway JSON payload")
    apk_base64: Optional[str] = Field(None, description="Optional attached APK bytes encoded in Base64")
    apk_filename: Optional[str] = Field(None, description="Optional APK file name")
    officer_badge: Optional[str] = Field("GATEWAY-AUTO", description="Ingesting gateway or monitoring officer badge")
    region: Optional[str] = Field("Central Zone", description="Jurisdiction zone or Unspecified")


class HarvestedEntities(BaseModel):
    telegram_handles: List[str] = Field(default_factory=list)
    telegram_links: List[str] = Field(default_factory=list)
    whatsapp_links: List[str] = Field(default_factory=list)
    crypto_wallets: List[ExtractedCryptoWallet] = Field(default_factory=list)
    ifsc_codes: List[str] = Field(default_factory=list)
    bank_accounts: List[str] = Field(default_factory=list)
    upi_ids: List[str] = Field(default_factory=list)
    phone_numbers: List[ExtractedPhoneNumber] = Field(default_factory=list)
    apk_urls: List[str] = Field(default_factory=list)
    syndicate_keywords: List[str] = Field(default_factory=list)


class InboundWebhookResponse(BaseModel):
    status: str
    webhook_event_id: str
    platform: str
    incident_id: str
    incident_title: str
    category: str = "Syndicate Recruitment Scam"
    severity: str  # "critical", "high", "medium", "low"
    sync_status: str = Field("synced", alias="_syncStatus")
    risk_score: float
    harvested_entities: HarvestedEntities
    apk_triage: Optional[Dict[str, Any]] = None
    cluster_id: Optional[str] = None
    created_at: str
    summary: str

    model_config = {"populate_by_name": True}


# ---------- Automated UPI Mule Account Freeze Dispatch via CFCFRMS / 1930 ----------

class ParseFinancialEntitiesRequest(BaseModel):
    text: str = Field(..., description="Raw citizen complaint, chat log, or note text")


class ParseFinancialEntitiesResponse(BaseModel):
    vpas: List[str] = Field(default_factory=list)
    phone_linked_vpas: List[str] = Field(default_factory=list)
    utrs: List[str] = Field(default_factory=list)
    ifsc_codes: List[str] = Field(default_factory=list)
    account_numbers: List[str] = Field(default_factory=list)
    extracted_count: int


class FreezeEvaluationRequest(BaseModel):
    vpa: str
    account_number: Optional[str] = None
    ifsc: Optional[str] = None
    utr_number: Optional[str] = None
    transaction_amount: float = 0.0
    transaction_timestamp_iso: Optional[str] = None
    recent_transactions: Optional[List[Dict[str, Any]]] = None
    is_digital_arrest: bool = False


class FreezeEvaluationResponse(BaseModel):
    vpa: str
    account_number: Optional[str] = None
    ifsc: Optional[str] = None
    utr_number: Optional[str] = None
    transaction_amount: float
    priority_tier: str
    sla_minutes: int
    action_directive: str
    graph_hop_distance: Optional[int] = None
    shortest_syndicate_path: List[str] = Field(default_factory=list)
    mule_probability: float
    velocity_score: float
    has_rapid_burst: bool
    total_volume: float
    evaluation_rationale: str
    evaluated_at: str


class DispatchFreezeRequest(BaseModel):
    incident_id: str
    suspect_vpa: str
    suspect_account: Optional[str] = None
    suspect_ifsc: Optional[str] = None
    utr_number: Optional[str] = None
    transaction_amount: float = 0.0
    transaction_timestamp_iso: Optional[str] = None
    recent_transactions: Optional[List[Dict[str, Any]]] = None
    officer_name: str = "Inspector R. K. Sharma"
    officer_badge_id: str = "OFF-DELHI-101"
    police_station: str = "Cyber Crime Police Station, Central Delhi"
    is_digital_arrest: bool = False
    victim_details: Optional[Dict[str, Any]] = None


class RecordBankAcknowledgmentRequest(BaseModel):
    bank_nodal_ref: str
    freeze_outcome: Literal[
        "FROZEN", "LIEN_MARKED", "REJECTED_INSUFFICIENT_FUNDS", "REJECTED_INVALID_ACCOUNT"
    ] = "FROZEN"
    notes: Optional[str] = None


class RevokeFreezeRequest(BaseModel):
    revoking_officer_badge_id: str
    revocation_reason: str


class FreezeRecordResponse(BaseModel):
    freeze_id: str
    incident_id: str
    suspect_vpa: str
    suspect_account: Optional[str] = None
    suspect_ifsc: Optional[str] = None
    utr_number: Optional[str] = None
    transaction_amount: float
    status: str
    priority_tier: str
    sla_minutes: int
    action_directive: str
    officer_badge_id: str
    officer_name: str
    police_station: str
    dispatched_at: str
    dispatched_at_ms: int
    acknowledged_at: Optional[str] = None
    acknowledged_at_ms: Optional[int] = None
    bank_nodal_ref: Optional[str] = None
    bank_response_time_ms: Optional[float] = None
    evaluation: Dict[str, Any]
    statutory_notice: Dict[str, Any]
    cfcfrms_payload: Dict[str, Any]
    audit_events: List[Dict[str, Any]] = Field(default_factory=list)


class FreezeStatsResponse(BaseModel):
    total_requests: int
    dispatched: int
    frozen: int
    rejected: int
    revoked: int
    tier1_immediate_stop: int
    tier2_provisional_freeze: int
    tier3_monitor: int
    average_bank_latency_ms: float
    total_amount_protected_inr: float

 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management



 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard



# ---------- Incident Resolution Quality Reviews ----------

class ResolutionReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    documentation_rating: int = Field(ge=1, le=5)
    feedback: str = Field(min_length=1, max_length=2000)

 feat/727-privacy-request-management
 feat/727-privacy-request-management
feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard


     # ============================================================

# ============================================================


# OFFLINE-FIRST FIELD SEIZURE & DEVICE TRIAGE COMPANION MODELS
# ============================================================

class FieldSeizureRecord(BaseModel):
    seizure_id: str
    case_id: str
    incident_id: Optional[str] = None
    officer_badge: str
    officer_name: str
    police_station: str = "Special Cyber Crime Cell, New Delhi"
    device_category: str  # smartphone, laptop, tablet, hard_drive, crypto_hardware_wallet, sim_card, feature_phone
    make_model: str
    imei1: Optional[str] = None
    imei2: Optional[str] = None
    mac_address: Optional[str] = None
    serial_number: Optional[str] = None
    seizure_bag_barcode: str
    faraday_bag_sealed: bool = True
    power_state_at_seizure: str = "powered_off"  # powered_on, powered_off, airplane_mode_locked, damaged
    sim_card_status: str = "removed_and_bagged"  # removed_and_bagged, kept_in_slot, no_sim
    seizure_location: Dict[str, Any] = Field(default_factory=dict)
    photo_hashes: List[str] = Field(default_factory=list)
    photo_thumbnails: List[str] = Field(default_factory=list)
    on_site_genesis_hash: str
    offline_timestamp_iso: str
    offline_timestamp_ms: int
    rfc3161_token: Dict[str, Any] = Field(default_factory=dict)
    genesis_receipt: Dict[str, Any] = Field(default_factory=dict)
    sync_status: str = "queued_offline"  # queued_offline, synced_verified, synced_tamper_flagged
    synced_at_iso: Optional[str] = None
    central_intake_hash: Optional[str] = None
    central_intake_at_iso: Optional[str] = None
    intake_verified_by_badge: Optional[str] = None
    tamper_flag: bool = False
    tamper_reason: Optional[str] = None
    chain_of_custody_events: List[Dict[str, Any]] = Field(default_factory=list)
    # NFC Hardware Token Sealer & Cryptographic Presence Fields
    nfc_token_uid: Optional[str] = None
    nfc_sealed_at_iso: Optional[str] = None
    nfc_sealed_by_badge: Optional[str] = None
    nfc_cmac_digest: Optional[str] = None
    nfc_tamper_evident_status: str = "UNSEALED"  # UNSEALED, SEALED_INTACT, TAMPER_DETECTED


class FieldSeizureCreateRequest(BaseModel):
    case_id: str
    officer_badge: str
    officer_name: str
    police_station: str = "Special Cyber Crime Cell, New Delhi"
    incident_id: Optional[str] = None
    device_category: str
    make_model: str
    imei1: Optional[str] = None
    imei2: Optional[str] = None
    mac_address: Optional[str] = None
    serial_number: Optional[str] = None
    seizure_bag_barcode: str
    faraday_bag_sealed: bool = True
    power_state_at_seizure: str = "powered_off"
    sim_card_status: str = "removed_and_bagged"
    seizure_location: Optional[Dict[str, Any]] = None
    photo_hashes: Optional[List[str]] = None
    photo_thumbnails: Optional[List[str]] = None
    offline_timestamp_ms: Optional[int] = None


class FieldSeizureSyncRequest(BaseModel):
    records: List[FieldSeizureRecord]
    sync_source: str = "kshemos_pwa_companion"
    synced_by_badge: str = "OFF-FIELD-01"


class CentralIntakeVerificationRequest(BaseModel):
    seizure_id: str
    verified_by_badge: str
    received_bag_barcode: str
    verified_imei1: Optional[str] = None
    verified_serial: Optional[str] = None
    verified_mac: Optional[str] = None
    verified_make_model: Optional[str] = None
    bag_seal_intact: bool = True
    intake_notes: Optional[str] = None


class FieldSeizureSyncResponse(BaseModel):
    synced_count: int
    conflict_count: int
    tamper_flagged_count: int
    records: List[FieldSeizureRecord]
    sync_timestamp_iso: str


class FieldSeizureStatsResponse(BaseModel):
    total_seizures: int
    offline_queued: int
    synced_clean: int
    tamper_flagged: int
    faraday_sealed_percent: float


# Cryptographic Evidence Chain-of-Custody NFC Hardware Token Models
class NfcTokenChallengeRequest(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    officer_badge: str


class NfcTokenChallengeResponse(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    challenge_nonce: str
    challenge_issued_at_iso: str
    expected_algorithm: str = "AES-128-CMAC"


class NfcSealTokenRequest(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    challenge_nonce: str
    cmac_signature: Optional[str] = None
    officer_badge: str
    officer_name: str
    sealing_location: Optional[str] = "Crime Scene / On-Site Raid"


class NfcSealTokenResponse(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    cmac_verified: bool
    nfc_tamper_evident_status: str
    genesis_hash_bound: str
    sealed_at_iso: str
    message: str


class NfcVerifyTokenRequest(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    challenge_nonce: str
    cmac_signature: Optional[str] = None
    verified_by_badge: str


class NfcTokenVerificationResponse(BaseModel):
    seizure_id: str
    nfc_token_uid: str
    verified: bool
    tamper_flag: bool
    tamper_reason: Optional[str] = None
    verification_timestamp_iso: str
    bound_genesis_hash: str


class CustodyHandoverRequest(BaseModel):
    seizure_id: str
    releasing_badge: str
    releasing_name: str
    receiving_badge: str
    receiving_name: str
    handover_type: str  # SEIZING_OFFICER_TO_MALKHANA, MALKHANA_TO_FSL, FSL_TO_MALKHANA, MALKHANA_TO_COURT
    receiving_entity: str  # e.g., "District Malkhana Evidence Locker", "Central Forensic Science Laboratory (CFSL)", "Special Cyber Court"
    nfc_token_uid: Optional[str] = None
    nfc_verified: bool = True
    bag_seal_status: str = "INTACT"  # INTACT, BROKEN, RESEALED
    handover_notes: Optional[str] = None


class CustodyLedgerEvent(BaseModel):
    event_id: str
    seizure_id: str
    sequence: int
    handover_type: str
    releasing_badge: str
    releasing_name: str
    receiving_badge: str
    receiving_name: str
    receiving_entity: str
    timestamp_iso: str
    bag_seal_status: str
    nfc_token_uid: Optional[str] = None
    nfc_verified: bool = True
    prev_event_hash: str
    event_hash: str
    digital_signature: str


class CustodyLedgerResponse(BaseModel):
    seizure_id: str
    total_events: int
    chain_intact: bool
    current_custodian: str
    current_entity: str
    nfc_token_uid: Optional[str] = None
    nfc_status: str
    events: List[CustodyLedgerEvent]


# ============================================================
# EMERGENCY FINANCIAL KILL-SWITCH & AADHAAR LOCK MODELS
# ============================================================

class EmergencyKillSwitchBankInfo(BaseModel):
    bank_id: str
    bank_name: str
    category: str
    ussd_code: str = "*99#"
    ussd_instructions: str
    sms_card_block_syntax: str
    sms_card_block_number: str
    sms_acc_freeze_syntax: Optional[str] = None
    sms_acc_freeze_number: Optional[str] = None
    sms_upi_disable_syntax: Optional[str] = None
    sms_upi_disable_number: Optional[str] = None
    phone_hotline: str
    phone_alt: Optional[str] = None
    netbanking_url: str
    mobile_app_name: str
    official_portal_guidance: str


class AadhaarBiometricLockStep(BaseModel):
    step_number: int
    title: str
    instruction: str
    warning: Optional[str] = None
    official_url: Optional[str] = None


class AadhaarBiometricLockGuide(BaseModel):
    overview: str
    why_lock_biometrics: str
    aeps_vulnerability_explanation: str
    myaadhaar_portal_url: str = "https://myaadhaar.uidai.gov.in"
    uidai_helpline: str = "1947"
    sms_1947_syntax: Dict[str, str] = Field(default_factory=dict)
    steps: List[AadhaarBiometricLockStep] = Field(default_factory=list)
    temporary_unlock_guidance: str


class EmergencyMitigationReceiptRequest(BaseModel):
    citizen_name: Optional[str] = "Citizen (Protected)"
    selected_bank_id: str
    bank_name: str
    card_last_4: Optional[str] = None
    account_last_4: Optional[str] = None
    actions_attempted: List[str] = Field(default_factory=list)
    reported_to_1930: bool = False
    reported_to_portal: bool = False
    aadhaar_biometrics_locked: bool = False
    aadhaar_qr_scanned: bool = False
    aadhaar_qr_scan_timestamp: Optional[str] = None
    aadhaar_last_4: Optional[str] = None
    aadhaar_signature_verified: bool = False
    incident_description: Optional[str] = None


class EmergencyMitigationReceipt(BaseModel):
    receipt_id: str
    citizen_name: str
    selected_bank_id: str
    bank_name: str
    timestamp_iso: str
    timestamp_ist: str
    timestamp_ms: int
    card_last_4: Optional[str] = None
    account_last_4: Optional[str] = None
    actions_attempted: List[str]
    reported_to_1930: bool
    reported_to_portal: bool
    aadhaar_biometrics_locked: bool
    aadhaar_qr_scanned: bool = False
    aadhaar_qr_scan_timestamp: Optional[str] = None
    aadhaar_last_4: Optional[str] = None
    aadhaar_signature_verified: bool = False
    rbi_circular_reference: str
    legal_disclaimer: str
    sha256_hash: str
    verification_token: str


# ============================================================
# SYNDICATE MULE RING MONEY-TRAIL & FLOW HOP RECONSTRUCTOR
# ============================================================

class MoneyTrailTransaction(BaseModel):
    utr_number: str
    timestamp_iso: str
    sender_account: str
    sender_bank: Optional[str] = "Originating Bank"
    sender_ifsc: Optional[str] = None
    receiver_account: str
    receiver_bank: Optional[str] = "Beneficiary Bank"
    receiver_ifsc: Optional[str] = None
    amount: float
    txn_type: str = "IMPS"  # IMPS, RTGS, NEFT, UPI, ATM_CASH, CRYPTO_OTC
    hop_level: Optional[int] = None


class MoneyTrailNode(BaseModel):
    account_id: str
    label: str
    bank_name: str
    ifsc_code: Optional[str] = None
    node_type: str  # victim, primary_mule, mule_hub, splitter_mule, exit_channel
    hop_level: int
    total_inflow: float
    total_outflow: float
    resting_balance: float
    inflow_count: int
    outflow_count: int
    is_mule_hub: bool = False
    mule_hub_score: float = 0.0
    transfer_velocity_minutes: Optional[float] = None
    freeze_priority: str = "TIER_3_MONITOR"  # TIER_1_CRITICAL_RESTING, TIER_2_HIGH_VELOCITY, TIER_3_MONITOR
    mule_score: float = 0.0  # 0.0 to 100.0 composite bottleneck score
    pagerank: float = 0.0  # NetworkX PageRank score
    betweenness_centrality: float = 0.0  # NetworkX Betweenness Centrality
    community_cluster_id: Optional[str] = None  # Louvain community cluster (e.g. CLUSTER-01)
    detected_archetypes: List[str] = Field(default_factory=list)  # RAPID_MICRO_CREDITS_SWEEP, DORMANT_ACCOUNT_REACTIVATION, HIGH_RISK_BORDER_CIRCLE_ROUTING


class MuleBehavioralArchetype(BaseModel):
    account_id: str
    archetype_type: str  # RAPID_MICRO_CREDITS_SWEEP, DORMANT_ACCOUNT_REACTIVATION, HIGH_RISK_BORDER_CIRCLE_ROUTING, BOTTLENECK_MULE_HUB
    severity: str  # CRITICAL, HIGH, MEDIUM
    risk_score: float  # 0.0 to 100.0
    matched_signals: List[str]
    description: str
    detected_at: str


class NetworkCommunityCluster(BaseModel):
    cluster_id: str
    cluster_name: str
    member_accounts: List[str]
    total_volume_inr: float
    internal_edge_count: int
    primary_hub_account: Optional[str] = None
    dominant_archetype: Optional[str] = None


class NetworkClusterAnalysisResponse(BaseModel):
    case_id: str
    total_nodes: int
    total_edges: int
    louvain_communities_count: int
    modularity_score: float
    communities: List[NetworkCommunityCluster]
    top_bottlenecks: List[Dict[str, Any]]
    archetype_detections: List[MuleBehavioralArchetype]
    analyzed_at_iso: str


class PMLASection12STRExportRequest(BaseModel):
    case_id: str = "CASE-2026-DELHI-01"
    reporting_entity_id: str = "RE-KSHEMOS-LE-0091"
    reporting_entity_name: str = "National Cyber Financial Fraud Triage Desk"
    officer_name: str = "Inspector R. K. Sharma"
    officer_badge_id: str = "CYBER-INV-7749"
    police_station: str = "Special Cyber Crime Police Station, Central District, Delhi"
    fir_number: Optional[str] = "FIR-2026-CYBER-8841"
    include_all_accounts: bool = True
    target_account_ids: Optional[List[str]] = None
    export_format: str = "JSON"  # JSON | XML | BOTH


class PMLASection12STRResponse(BaseModel):
    report_reference_no: str
    statutory_authority: str = "Section 12 Prevention of Money Laundering Act, 2002 (PMLA)"
    fiu_ind_reporting_entity_id: str
    case_id: str
    fir_number: str
    reporting_timestamp_iso: str
    total_suspected_amount_inr: float
    suspect_accounts_count: int
    grounds_of_suspicion: List[str]
    louvain_network_clusters: List[Dict[str, Any]]
    suspicious_transactions: List[Dict[str, Any]]
    suspicious_subjects: List[Dict[str, Any]]
    str_json_payload: Dict[str, Any]
    fiu_finnet_xml: str
    hash_sha256: str


class MoneyTrailHopFlow(BaseModel):
    from_hop: int
    to_hop: int
    source_node: str
    target_node: str
    amount: float
    utr_number: str
    timestamp_iso: str
    velocity_minutes: Optional[float] = None


class SankeyNode(BaseModel):
    id: str
    name: str
    hop: int
    category: str
    amount: float


class SankeyLink(BaseModel):
    source: str
    target: str
    value: float
    utr: str


class SankeyDiagramData(BaseModel):
    nodes: List[SankeyNode]
    links: List[SankeyLink]


class Section102CrPCScheduleItem(BaseModel):
    schedule_index: int
    beneficiary_account: str
    bank_name: str
    ifsc_code: str
    branch_name: Optional[str] = None
    suspect_name: Optional[str] = None
    seized_amount_resting_inr: float
    total_fraud_received_inr: float
    utr_references: List[str]
    freeze_mandate_priority: str
    statutory_grounds: str


class Section102CrPCScheduleResponse(BaseModel):
    schedule_id: str
    case_id: str
    investigating_officer: str
    police_station: str
    total_resting_amount_inr: float
    total_dispersed_amount_inr: float
    accounts_count: int
    mule_hubs_count: int
    items: List[Section102CrPCScheduleItem]
    statutory_declaration: str
    generated_at_iso: str
    schedule_hash: str


class MoneyTrailIngestionRequest(BaseModel):
    case_id: str = "CASE-2026-DELHI-01"
    raw_csv: Optional[str] = None
    transactions: Optional[List[MoneyTrailTransaction]] = None
    format: str = "CSV"  # CSV | CFCFRMS_JSON


class MoneyTrailAnalysisResponse(BaseModel):
    case_id: str
    total_volume_inr: float
    total_victims: int
    total_mules: int
    mule_hubs: List[str]
    active_resting_balance_inr: float
    nodes: List[MoneyTrailNode]
    edges: List[MoneyTrailHopFlow]
    sankey_data: SankeyDiagramData
    section_102_schedule: Section102CrPCScheduleResponse
    network_clusters: Optional[List[Dict[str, Any]]] = None
    bottleneck_mule_nodes: Optional[List[str]] = None


class Section102PdfGenerationRequest(BaseModel):
    case_id: str = "CASE-2026-DELHI-01"
    officer_name: str = "Inspector R. K. Sharma"
    officer_badge_id: str = "CYBER-INV-7749"
    police_station: str = "Special Cyber Crime Police Station, Central District, Delhi"
    fir_number: Optional[str] = None
    court_jurisdiction: Optional[str] = None
    complaint_ref: Optional[str] = None
    account_ids: Optional[List[str]] = None
    accounts: Optional[List[Dict[str, Any]]] = None
    resting_balance_threshold_inr: Optional[float] = None


class Section102NoticePreviewResponse(BaseModel):
    requisition_id: str
    case_id: str
    fir_number: str
    court_jurisdiction: str
    complaint_ref: str
    statutory_authority: str
    issuing_authority: Dict[str, str]
    issued_at_iso: str
    accounts: List[Dict[str, Any]]
    total_freeze_amount_inr: float
    sha256_digest: str


# ---------- Automated Registrar & Hosting Abuse Takedown Notice Generator ----------

TakedownLifecycleStatus = Literal[
    "DISPATCHED",
    "API_DISPATCHED",
    "UNDER_REVIEW",
    "DOMAIN_SUSPENDED",
    "SLA_BREACHED",
]


class DnsResolutionRecords(BaseModel):
    domain: str = Field(..., description="Target domain, e.g. sbi-kyc-alert.top")
    a_records: List[str] = Field(default_factory=list, description="Resolved IPv4 addresses")
    cname_records: List[str] = Field(default_factory=list, description="CNAME aliases")
    ns_records: List[str] = Field(default_factory=list, description="Authoritative nameservers")
    mx_records: List[str] = Field(default_factory=list, description="Mail exchange records")
    ip_address: Optional[str] = Field(default=None, description="Primary ingress or origin IP")
    asn: Optional[str] = Field(default=None, description="Autonomous System Number (e.g. AS13335, AS16509)")
    hosting_provider: str = Field(..., description="Hosting company (Cloudflare, AWS, Hostinger, Namecheap, etc.)")
    registrar_name: str = Field(..., description="Domain registrar name")
    registrar_abuse_email: str = Field(..., description="ICANN designated abuse email for registrar")
    hosting_abuse_email: str = Field(..., description="Host abuse desk email")
    ssl_issuer: Optional[str] = Field(default=None, description="SSL certificate authority")
    ssl_valid_until: Optional[str] = Field(default=None, description="SSL expiry timestamp")
    resolved_at: int = Field(..., description="Timestamp of DNS query resolution in milliseconds")


class TakedownEvidencePackage(BaseModel):
    target_url: str = Field(..., description="Exact malicious phishing or extortion URL")
    sha256_dom_hash: str = Field(..., description="Cryptographic SHA-256 fingerprint of captured HTML DOM")
    html_dom_snippet: str = Field(..., description="Sanitized source snippet of credential harvesting form")
    screenshot_vault_id: Optional[str] = Field(default=None, description="Evidence vault artifact reference for full-page screenshot")
    screenshot_filename: Optional[str] = Field(default="evidence_capture.png", description="Evidence capture screenshot file name")
    malicious_indicators: List[str] = Field(default_factory=list, description="Forensic indicators of compromise (IoCs)")
    target_brand_impersonated: str = Field(..., description="Brand, agency, or institution spoofed")


class TakedownNoticeRequest(BaseModel):
    target_url: str = Field(..., description="Phishing or scam URL, e.g. https://sbi-kyc-alert.top/login.php")
    incident_id: Optional[str] = Field(default=None, description="Optional associated KshemOS incident ID")
    brand_impersonated: Optional[str] = Field(default=None, description="Spoofed bank, police, or corporate brand")
    officer_badge_id: str = Field(default="OFF-DELHI-104", description="Investigating officer badge ID")
    officer_name: str = Field(default="Inspector Rajesh Sharma", description="Officer full legal name")
    officer_email: str = Field(default="cybercell.delhi@gov.in", description="Official police or cyber desk email")
    include_cert_in_cc: bool = Field(default=True, description="Whether to include incident@cert-in.org.in in CC")
    urgency_level: Literal["CRITICAL_IMMINENT_FRAUD", "HIGH_CREDENTIAL_PHISH", "MODERATE_IMPERSONATION"] = "CRITICAL_IMMINENT_FRAUD"
    custom_notes: Optional[str] = Field(default=None, description="Additional context or judicial complaint reference")
    save_to_evidence_vault: bool = Field(default=True, description="Whether to seal certified package in Evidence Vault")


class TakedownNoticeRecord(BaseModel):
    notice_id: str = Field(..., description="Unique takedown notice ID, e.g. ABUSE-2026-1001")
    target_url: str = Field(..., description="Malicious URL")
    target_domain: str = Field(..., description="Domain name")
    dns_records: DnsResolutionRecords
    evidence_package: TakedownEvidencePackage
    cert_in_reference_id: str = Field(..., description="Statutory CERT-In incident tracking ID")
    rfc_email_subject: str = Field(..., description="RFC-compliant abuse email subject line")
    rfc_email_body: str = Field(..., description="Full certified takedown email text with legal clauses")
    primary_recipient: str = Field(..., description="Primary abuse email address (host or registrar)")
    cc_recipients: List[str] = Field(default_factory=list, description="CC recipient addresses")
    status: TakedownLifecycleStatus = Field(default="DISPATCHED")
    dispatched_at: int = Field(..., description="Timestamp of dispatch in ms")
    sla_deadline: int = Field(..., description="SLA cutoff timestamp in ms (typically 6-24 hrs)")
    sla_breached: bool = Field(default=False)
    domain_offline: bool = Field(default=False, description="Whether domain currently fails DNS resolution or returns HTTP error")
    current_nameservers: List[str] = Field(default_factory=list)
    lifecycle_events: List[Dict[str, Any]] = Field(default_factory=list)
    vaulted_evidence_id: Optional[str] = None
    officer_badge_id: str
    officer_name: str
    api_dispatch_results: List[Dict[str, Any]] = Field(default_factory=list, description="Automated API dispatch receipts from Cloudflare, Safe Browsing, and CERT-In")


class TakedownNoticeStatusUpdateRequest(BaseModel):
    new_status: TakedownLifecycleStatus
    officer_badge_id: str = Field(default="OFF-DELHI-104")
    notes: Optional[str] = None

class TakedownStatsResponse(BaseModel):
    total_notices_dispatched: int
    active_under_review: int
    domains_suspended: int
    sla_breached_count: int
    offline_domains_detected: int
    average_takedown_time_hours: float


# =============================================================================
# BRAND HOMOGLYPH TYPOSQUATTING RADAR & PHISHING KIT CLONER MODELS
# =============================================================================

class PhishingScrapedFormField(BaseModel):
    name: str
    field_type: str  # text, password, number, email, hidden
    placeholder: Optional[str] = None
    credential_type: Literal[
        "NETBANKING_USERNAME",
        "NETBANKING_PASSWORD",
        "OTP_VERIFICATION",
        "DEBIT_CREDIT_CARD",
        "CARD_CVV",
        "CARD_EXPIRY",
        "ATM_PIN",
        "AADHAAR_NUMBER",
        "PAN_NUMBER",
        "MOBILE_NUMBER",
        "GENERIC_INPUT",
    ]


class PhishingScrapedForm(BaseModel):
    form_id: Optional[str] = None
    action_url: str
    method: str = "POST"
    fields: List[PhishingScrapedFormField] = Field(default_factory=list)
    credential_harvesting_risk: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]


class PhishingC2Endpoint(BaseModel):
    endpoint_url: str
    endpoint_type: Literal[
        "TELEGRAM_BOT_C2",
        "PHP_EXFILTRATION_SCRIPT",
        "DISCORD_WEBHOOK",
        "REMOTE_REST_DROP",
        "DYNAMIC_DNS_DROP",
    ]
    risk_level: Literal["CRITICAL", "HIGH"]
    extracted_token_or_chat: Optional[str] = None
    detection_signature: str


class PhishingScrapeResult(BaseModel):
    target_url: str
    target_domain: str
    page_title: str
    dom_sha256: str
    dom_html_preview: str
    screenshot_base64_preview: Optional[str] = None
    screenshot_filename: str = "phishing_dom_evidence.png"
    extracted_forms: List[PhishingScrapedForm] = Field(default_factory=list)
    c2_drop_endpoints: List[PhishingC2Endpoint] = Field(default_factory=list)
    phishing_kit_family: str
    is_live_phishing: bool = True
    scraped_at_iso: str
    forensic_summary: str


class BrandHomoglyphDetection(BaseModel):
    detection_id: str
    rogue_domain: str
    canonical_brand: str
    canonical_domain: str
    similarity_algorithm: Literal[
        "Damerau-Levenshtein",
        "Homoglyph-Punycode",
        "Combosquatting",
        "Bit-Squatting",
        "Subdomain-Crafting",
    ]
    similarity_score: float = Field(..., ge=0.0, le=1.0)
    edit_distance: int
    homoglyph_replacements: Dict[str, str] = Field(default_factory=dict)
    ct_log_source: str
    ssl_cert_issuer: str
    detected_at_iso: str
    live_dns_status: Literal["ACTIVE_ONLINE", "NXDOMAIN", "HOSTING_PROXIED", "PARKED"]
    scraped_evidence: Optional[PhishingScrapeResult] = None
    takedown_status: Literal[
        "NEW_RADAR_FLAG",
        "SCRAPED",
        "TAKEDOWN_QUEUED",
        "TAKEDOWN_DISPATCHED",
        "RESOLVED",
    ] = "NEW_RADAR_FLAG"
    linked_notice_id: Optional[str] = None


class CtLogIngestRequest(BaseModel):
    domain: str = Field(..., description="Certificate Transparency domain entry")
    issuer: Optional[str] = Field("Let's Encrypt Authority X3", description="Certificate Authority issuer")
    san_entries: Optional[List[str]] = Field(default_factory=list, description="Subject Alternative Names (SAN)")
    auto_scrape: bool = Field(default=True, description="Whether to trigger headless phishing scraper immediately")


class DomainScrapeRequest(BaseModel):
    domain_or_url: str = Field(..., description="Suspicious phishing domain or full URL")
    brand_hint: Optional[str] = Field(None, description="Optional target brand hint")


class OneTapTakedownRequisitionRequest(BaseModel):
    detection_id: str = Field(..., description="Radar detection ID to convert to official takedown")
    officer_badge_id: str = Field(default="OFF-DELHI-104", description="Investigating officer badge ID")
    officer_name: str = Field(default="Inspector Rajesh Sharma", description="Officer full legal name")
    officer_email: str = Field(default="cybercell.delhi@gov.in", description="Official police email")
    include_cert_in_cc: bool = Field(default=True, description="Whether to include CERT-In in CC")
    urgency_level: Literal["CRITICAL_IMMINENT_FRAUD", "HIGH_CREDENTIAL_PHISH", "MODERATE_IMPERSONATION"] = "CRITICAL_IMMINENT_FRAUD"


class OneTapTakedownRequisitionResponse(BaseModel):
    detection_id: str
    notice_record: TakedownNoticeRecord
    action_taken: str
    cert_in_incident_ref: str
    message: str


class ProtectedBrandInfo(BaseModel):
    brand_name: str
    canonical_domain: str
    category: Literal["BANKING_PSU", "BANKING_PRIVATE", "PAYMENT_UPI", "GOVERNMENT_STATUTORY", "UTILITY_POWER"]
    keywords: List[str]


class ProtectedBrandDirectoryResponse(BaseModel):
    total_protected_brands: int
    brands: List[ProtectedBrandInfo]


# =============================================================================
# MULTILINGUAL AUTOMATED VOICE SAFETY HOTLINE MODELS
# =============================================================================

class VoiceHotlineLanguageInfo(BaseModel):
    code: str = Field(..., description="ISO 639-1 language code e.g. hi, ta, te")
    name: str = Field(..., description="English name of language")
    native_name: str = Field(..., description="Autonym in native script")
    dtmf_key: str = Field(..., description="DTMF digit assigned for selection")
    tts_locale: str = Field(..., description="BCP 47 language tag e.g. hi-IN")


class VoiceHotlineCallRequest(BaseModel):
    caller_phone: Optional[str] = Field(default="+91 98765 43210", description="Caller phone number (anonymized in logs)")
    initial_language: Optional[str] = Field(default="en", description="Default initial language (en, hi, ta, te, kn, bn, mr, gu, ml, pa)")
    telecom_circle: Optional[str] = Field(default="Delhi", description="Telecom circle of the incoming line")
    is_forwarded_call: bool = Field(default=False, description="Whether call was forwarded from citizen active call")
    target_bank_id: Optional[str] = Field(default="sbi", description="Bank identifier for tailoring defensive actions")


class VoiceHotlineInputRequest(BaseModel):
    session_id: str = Field(..., description="Unique IVR session identifier")
    dtmf_digit: str = Field(..., description="DTMF keypad press (1, 2, 3...)")
    speech_input: Optional[str] = Field(default=None, description="Optional transcribed voice utterance")
    target_bank_id: Optional[str] = Field(default=None, description="Optional bank identifier for defensive SMS customization")


class VoiceHotlinePromptResponse(BaseModel):
    session_id: str
    current_step: str
    selected_language: str
    audio_text: str
    audio_locale: str
    allowed_dtmf_keys: List[str]
    claimed_authority: Optional[bool] = None
    demanded_money: Optional[bool] = None
    reassurance_delivered: bool = False
    sms_dispatched: bool = False
    sms_summary: Optional[str] = None
    nearest_cyber_desk: Optional[str] = None
    triage_incident_id: Optional[str] = None
    defensive_actions: Optional[Dict[str, Any]] = None
    is_completed: bool = False


class VoiceHotlineSessionRecord(BaseModel):
    session_id: str
    caller_phone_masked: str
    language: str
    telecom_circle: str
    call_status: str
    created_at: int
    updated_at: int
    current_step: str
    dtmf_history: List[Dict[str, Any]] = Field(default_factory=list)
    claimed_authority: Optional[bool] = None
    demanded_money: Optional[bool] = None
    reassurance_delivered: bool = False
    sms_dispatched: bool = False
    sms_text: Optional[str] = None
    nearest_cyber_desk: Optional[str] = None
    triage_incident_id: Optional[str] = None
    target_bank_id: Optional[str] = "sbi"
    defensive_actions: Optional[Dict[str, Any]] = None


# ---------- Telephony Gateway & Real-Time ASR Models ----------

class TelephonyWebhookRequest(BaseModel):
    gateway: str = Field(default="twilio", description="telephony provider: twilio, exotel, sip, asterisk")
    call_sid: str = Field(default_factory=lambda: f"CALL-{uuid.uuid4().hex[:12].upper()}")
    from_number: str = Field(default="+919876543210", description="Caller phone number")
    to_number: str = Field(default="+91180057436", description="Hotline DID number")
    digits: Optional[str] = Field(default=None, description="DTMF keypad entry received")
    speech_result: Optional[str] = Field(default=None, description="Speech utterance transcribed by telephony provider")
    call_status: str = Field(default="in-progress", description="Call state: ringing, in-progress, completed")
    telecom_circle: Optional[str] = Field(default="Delhi", description="Incoming telecom circle")
    session_id: Optional[str] = Field(default=None, description="Existing IVR session identifier if subsequent turn")
    target_bank_id: Optional[str] = Field(default="sbi", description="Citizen primary bank for defensive action blast")


class TelephonyWebhookResponse(BaseModel):
    gateway: str
    session_id: str
    status: str
    action: str
    spoken_prompt: str
    audio_locale: str
    xml_payload: Optional[str] = None
    json_dialplan: Optional[Dict[str, Any]] = None
    defensive_actions: Optional[Dict[str, Any]] = None


class AsrIntentExtractionRequest(BaseModel):
    audio_base64: Optional[str] = Field(default=None, description="Base64 encoded WAV/MP3 speech segment")
    speech_text: Optional[str] = Field(default=None, description="Raw speech utterance text")
    language_hint: Optional[str] = Field(default=None, description="Language hint: en, hi, ta, te, kn, bn, mr, gu, ml, pa")
    caller_phone: Optional[str] = Field(default=None, description="Caller phone")


class AsrIntentExtractionResponse(BaseModel):
    detected_language: str
    language_name: str
    transcription: str
    confidence_score: float
    scam_intent: str
    intent_description: str
    extracted_entities: Dict[str, Any] = Field(default_factory=dict)
    risk_level: str
    recommended_reassurance: str
    suggested_action: str


class DefensiveSmsBlastRequest(BaseModel):
    caller_phone: str = Field(default="+91 98765 43210", description="Citizen recipient mobile number")
    bank_id: Optional[str] = Field(default="sbi", description="Bank identifier (sbi, hdfc, icici, axis, pnb, etc.)")
    telecom_circle: Optional[str] = Field(default="Delhi", description="Telecom circle for nearest cyber police desk")
    aadhaar_last4: Optional[str] = Field(default="8892", description="Last 4 digits of Aadhaar for UIDAI biometric lock command")
    account_last4: Optional[str] = Field(default="4512", description="Last 4 digits of bank account for instant freeze")
    card_last4: Optional[str] = Field(default="1098", description="Last 4 digits of debit card for instant block")


class DefensiveSmsBlastResponse(BaseModel):
    recipient_phone: str
    bank_id: str
    bank_name: str
    ussd_code: str
    ussd_deep_link: str
    bank_card_block_syntax: str
    bank_card_block_number: str
    bank_sms_deep_link: str
    aadhaar_lock_syntax: str
    aadhaar_lock_deep_link: str
    bank_fraud_hotline: str
    national_cyber_helpline: str
    full_sms_body: str
    dispatched_at_iso: str
    delivery_status: str


# ---------- Voice Deepfake & Synthetic Audio Impersonation Detector ----------

class AcousticAnomalySpan(BaseModel):
    start_ms: float = Field(..., description="Start offset of acoustic anomaly in milliseconds")
    end_ms: float = Field(..., description="End offset of acoustic anomaly in milliseconds")
    anomaly_type: str = Field(..., description="Category of anomaly, e.g. PITCH_FREEZE_FLATLINING, VOCODER_HIGH_FREQ_SMEARING")
    confidence_score: float = Field(..., ge=0.0, le=1.0, description="Detection confidence for this span")
    explanation: str = Field(..., description="Forensic acoustic reason for anomaly")
    severity: Literal["low", "medium", "high", "critical"] = "medium"


class SpectralMetrics(BaseModel):
    jitter_pct: float = Field(..., description="Cycle-to-cycle fundamental frequency perturbation percentage (Normal: 0.5% - 1.2%)")
    shimmer_pct: float = Field(..., description="Cycle-to-cycle amplitude perturbation percentage (Normal: 1.5% - 3.8%)")
    hnr_db: float = Field(..., description="Harmonics-to-Noise Ratio in decibels (Normal human voiced: 14 - 24 dB)")
    spectral_rolloff_hz: float = Field(..., description="High-frequency rolloff / Nyquist attenuation cutoff in Hertz")
    vocoder_footprint_score: float = Field(..., ge=0.0, le=1.0, description="Neural vocoder checkerboard / transposed-conv artifact likelihood")
    pitch_stability_index: float = Field(..., ge=0.0, le=1.0, description="Robotic unnatural pitch rigidity index (1.0 = completely frozen F0)")


class VoiceDeepfakeInspectionRequest(BaseModel):
    audio_data: str = Field(..., description="Base64-encoded audio bytes, audio data URI, or sample content")
    file_name: str = Field(default="voice_evidence.wav", description="File name with extension (.wav, .mp3, .m4a)")
    duration_seconds: Optional[float] = Field(default=None, description="Optional audio duration in seconds")
    case_id: Optional[str] = Field(default="CASE-2026-ARREST-VOICE", description="Associated investigation or triage case ID")
    caller_claimed_identity: Optional[str] = Field(default=None, description="Claimed identity (e.g. Grandson, CBI Officer, Mumbai Police)")
    scam_context: Optional[str] = Field(default="Digital Arrest / Family Extortion", description="Scenario context")
    save_to_evidence_vault: bool = Field(default=True, description="Whether to ingest directly into Evidence Vault")
    officer_badge_id: Optional[str] = Field(default="CITIZEN-SAFETY-PORTAL", description="Reporting citizen or inspecting officer badge ID")


class VoiceDeepfakeInspectionResponse(BaseModel):
    inspection_id: str
    file_name: str
    file_sha256: str
    file_size_bytes: int
    duration_seconds: float
    synthetic_probability_score: float = Field(..., ge=0.0, le=1.0, description="Score 0.0 to 1.0 (0=natural, 1=synthetic)")
    risk_band: Literal["LOW_PROBABILITY_NATURAL", "SUSPICIOUS", "HIGH_PROBABILITY_SYNTHETIC"]
    verdict_summary: str
    spectral_metrics: SpectralMetrics
    anomaly_spans: List[AcousticAnomalySpan]
    tactical_guidance: str
    tactical_checklist: List[str]
    vaulted_evidence_id: Optional[str] = None
    inspection_timestamp: int
    caller_claimed_identity: Optional[str] = None


class VoiceDeepfakeStatsResponse(BaseModel):
    total_evaluated: int
    high_synthetic_detected: int
    suspicious_detected: int
    natural_confirmed: int
    vault_evidence_preserved: int


class VoiceDeepfakeStreamTelemetry(BaseModel):
    type: str = "telemetry"
    timestamp_ms: int
    buffer_duration_sec: float
    synthetic_prob: float = Field(..., ge=0.0, le=1.0)
    jitter_pct: float
    shimmer_pct: float
    hnr_db: float
    spectral_flux: float
    jitter_anomaly: bool
    shimmer_anomaly: bool
    hnr_anomaly: bool
    vocoder_footprint_score: float
    risk_band: Literal["LOW_PROBABILITY_NATURAL", "SUSPICIOUS", "HIGH_PROBABILITY_SYNTHETIC"]
    tactical_guidance: str
    tactical_checklist: List[str] = Field(default_factory=list)
    amplitudes: List[float] = Field(default_factory=list)
    is_silent_frame: bool = False

# ---------- Privacy-Preserving Regional Threat Broadcast & Micro-Advisory Mesh ----------

MicroAdvisoryStatus = Literal[
    "DRAFTED_PENDING_APPROVAL",
    "PUBLISHED_ACTIVE",
    "DISMISSED",
    "EXPIRED",
]


class RegionalThreatCluster(BaseModel):
    cluster_id: str = Field(..., description="Unique cluster ID, e.g. CLUST-DELHI-NORTH-01")
    service_area_id: str = Field(..., description="Target service area ID, e.g. SA-NORTH-01")
    service_area_name: str = Field(..., description="Metropolitan service area name")
    police_station_circle: str = Field(..., description="Designated police station jurisdiction")
    postal_pincodes: List[str] = Field(default_factory=list, description="Target postal pin codes")
    scam_category: str = Field(..., description="Category: electricity_bill_scam, digital_arrest, etc.")
    scam_category_label: str = Field(..., description="Human-readable scam label")
    complaint_count: int = Field(..., ge=3, description="Aggregated report count within 24h window (3+ required)")
    first_complaint_timestamp: int
    last_complaint_timestamp: int
    window_hours: float = Field(..., le=24.0, description="Elapsed hours of cluster window (<= 24.0h)")
    privacy_guarantee: str = Field(default="K-Anonymity Verified: Zero PII or individual loss figures retained")
    anonymized_report_refs: List[str] = Field(default_factory=list)


class RegionalMicroAdvisory(BaseModel):
    advisory_id: str = Field(..., description="Unique micro-advisory identifier e.g. ADV-MESH-2026-101")
    cluster_id: str = Field(..., description="Associated threat cluster reference")
    title: str = Field(..., description="Headline alert, e.g. 'Notice: Fake electricity bill payment SMS active in North Delhi area.'")
    summary_guidance: str = Field(..., description="Human-readable plain language advisory guidance")
    scam_category: str
    service_area_id: str
    service_area_name: str
    police_station_circle: str
    target_pincodes: List[str]
    geofence_center: Dict[str, float] = Field(default_factory=lambda: {"lat": 28.6920, "lng": 77.2150})
    geofence_radius_km: float = Field(default=5.5)
    polygon_geojson: Optional[Dict[str, Any]] = None
    estimated_citizen_reach: Optional[int] = None
    multi_zone_summary: Optional[str] = None
    affected_police_circles: List[str] = Field(default_factory=list)
    complaints_aggregated: int
    window_hours: float
    status: MicroAdvisoryStatus = Field(default="DRAFTED_PENDING_APPROVAL")
    urgency: Literal["low", "medium", "high", "critical"] = "high"
    action_checklist: List[str] = Field(default_factory=list)
    drafted_at: int
    published_at: Optional[int] = None
    approved_by_commander_badge: Optional[str] = None
    approved_by_commander_name: Optional[str] = None
    active_portal_banner_text: str


class AdvisoryBroadcastCreateRequest(BaseModel):
    title: str = Field(..., description="Advisory bulletin headline title")
    summary_guidance: str = Field(..., description="Actionable plain-language citizen guidance")
    scam_category: str = Field(default="electricity_bill_scam", description="Category of scam threat")
    urgency: Literal["low", "medium", "high", "critical"] = "high"
    polygon_geojson: Dict[str, Any] = Field(
        ...,
        description="GeoJSON Polygon geometry object with vertex coordinates [[[lng, lat], ...]]",
    )
    target_pincodes: Optional[List[str]] = Field(default=None, description="Affected postal pin codes")
    police_station_circle: Optional[str] = Field(default=None, description="Primary police station circle")
    service_area_id: Optional[str] = Field(default=None, description="Primary service area ID")
    estimated_citizen_reach: Optional[int] = Field(default=None, description="Estimated citizen population reach")
    action_checklist: List[str] = Field(default_factory=list)
    commander_badge_id: Optional[str] = Field(default="CMD-DELHI-NORTH")
    commander_name: Optional[str] = Field(default="DCP Vikram Malhotra")


class CommanderSignoffRequest(BaseModel):
    commander_badge_id: str = Field(default="CMD-DELHI-NORTH", description="Authorizing commander badge")
    commander_name: str = Field(default="DCP Vikram Malhotra", description="Commanding officer name")
    action: Literal["approve_publish", "dismiss"] = "approve_publish"
    notes: Optional[str] = None


class CitizenMeshAdvisoryQuery(BaseModel):
    pincode: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    service_area_id: Optional[str] = None


class RegionalThreatMeshStats(BaseModel):
    total_active_clusters: int
    drafted_pending_signoff: int
    published_active_advisories: int
    covered_pincodes_count: int
    total_reports_aggregated: int


# ---------- Stage & Uniform Inspector / Voice Safety Hotline (restored) ----------

class StageUniformInspectionRequest(BaseModel):
    image_data: str = Field(..., description="Base64 encoded screenshot data or image URL")
    file_name: str = Field(default="video_call_screenshot.png")
    claimed_agency: Optional[str] = Field(default="CBI", description="Claimed agency e.g. CBI, Mumbai Police, Delhi Police, Customs, Supreme Court")
    claimed_officer_name: Optional[str] = Field(default=None, description="Name claimed on video call")
    case_id: Optional[str] = Field(default=None, description="Associated KshemOS Case ID")
    save_to_evidence_vault: bool = Field(default=True, description="Automatically preserve in Evidence Vault")
    notes: Optional[str] = None


class MoireClusterBox(BaseModel):
    x: float
    y: float
    width: float
    height: float
    intensity: float = 0.0
    pattern_type: str = "lcd_lattice"


class ScreenRecaptureAnalysis(BaseModel):
    screen_recapture_detected: bool = False
    moire_frequency_index: float = Field(default=0.0, ge=0.0, le=1.0)
    edge_glint_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_rating: str = Field(default="AUTHENTIC_DIRECT_CAPTURE", description="HIGH_PROBABILITY_RECAPTURE, SUSPICIOUS_RECAPTURE, AUTHENTIC_DIRECT_CAPTURE")
    bezel_detected: bool = False
    specular_glare_detected: bool = False
    color_temp_discrepancy: float = 0.0
    recapture_explanation: str = "Lattice pattern detected: This image appears to be a photograph of an LCD monitor."
    moire_clusters: List[MoireClusterBox] = Field(default_factory=list)
    heatmap_grid: List[List[float]] = Field(default_factory=list)


class VisualArtifactHallmark(BaseModel):
    hallmark_type: str = Field(..., description="e.g. virtual_chroma_fringe, perspective_warp, non_standard_stars")
    severity: str = Field(..., description="critical, high, medium, low")
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    title: str
    description: str
    bounding_box: Optional[Dict[str, float]] = Field(default=None, description="Normalized coordinates x, y, width, height")
    regulation_reference: Optional[str] = None


class UniformInspectionResult(BaseModel):
    claimed_agency: str
    claimed_rank: Optional[str] = None
    uniform_matches_agency: bool
    insignia_validity: str = Field(..., description="forged, suspicious, compliant, inconclusive")
    star_count_discrepancy: Optional[str] = None
    discrepancies: List[str] = Field(default_factory=list)
    official_regulation_summary: str


class StageUniformInspectionResponse(BaseModel):
    inspection_id: str
    image_sha256: str
    is_synthetic_stage: bool
    stage_forgery_score: float = Field(..., ge=0.0, le=1.0)
    risk_verdict: str = Field(..., description="CRITICAL_FORGERY_DETECTED, HIGH_RISK_STAGE, SUSPICIOUS, INCONCLUSIVE")
    detected_hallmarks: List[VisualArtifactHallmark]
    uniform_evaluation: UniformInspectionResult
    exif_metadata: Dict[str, Any] = Field(default_factory=dict)
    statutory_bnss_notice: str
    vaulted_evidence_id: Optional[str] = None
    inspection_timestamp: int
    screen_recapture_detected: bool = False
    moire_frequency_index: float = Field(default=0.0, ge=0.0, le=1.0)
    edge_glint_score: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence_rating: str = Field(default="AUTHENTIC_DIRECT_CAPTURE", description="HIGH_PROBABILITY_RECAPTURE, SUSPICIOUS_RECAPTURE, AUTHENTIC_DIRECT_CAPTURE")
    screen_recapture_analysis: Optional[ScreenRecaptureAnalysis] = None


class UniformRegulationRecord(BaseModel):
    agency_id: str
    agency_name: str
    authorized_attire: str
    shoulder_rank_insignia: str
    collar_insignia_rules: str
    official_id_credential: str
    common_scam_forgeries: List[str]


class StageInspectionStatsResponse(BaseModel):
    total_inspected: int
    critical_forgeries_detected: int
    cbi_impersonations: int
    police_uniform_forgeries: int
    vault_evidence_preserved: int


# ---------- AI Digital Arrest Video Call Interceptor & Watermark Analyzer ----------

class AnomalyBoundingBox(BaseModel):
    x: float
    y: float
    width: float
    height: float
    label: str
    intensity: float = Field(default=0.0, ge=0.0, le=1.0)
    color: str = "red"


class VideoFrameAnomaly(BaseModel):
    frame_index: int
    timestamp_sec: float
    gaze_divergence_angle_deg: float
    head_pose_yaw: float
    head_pose_pitch: float
    head_pose_roll: float
    collar_boundary_discontinuity: float = Field(..., ge=0.0, le=1.0)
    badge_mismatch_score: float = Field(..., ge=0.0, le=1.0)
    synthetic_confidence: float = Field(..., ge=0.0, le=1.0)
    anomaly_heatmaps: List[AnomalyBoundingBox] = Field(default_factory=list)
    anomaly_flags: List[str] = Field(default_factory=list)
    preview_thumbnail: Optional[str] = None


class EmblemTemplateMatchResult(BaseModel):
    emblem_detected: bool = False
    matched_agency_id: Optional[str] = None
    agency_name: Optional[str] = None
    official_registry_crest: Optional[str] = None
    is_authorized: bool = False
    resolution_ratio: float = 1.0
    is_low_res_pasted: bool = False
    perspective_divergence_deg: float = 0.0
    epaulet_star_count: int = 0
    collar_star_detected: bool = False
    verdict_notes: List[str] = Field(default_factory=list)


class VideoForensicAnalysisRequest(BaseModel):
    video_data: Optional[str] = Field(default=None, description="Base64 encoded video stream or sample")
    frames: Optional[List[str]] = Field(default=None, description="Pre-sampled video frames as base64 images")
    sampling_fps: float = Field(default=5.0, description="Sampling rate in frames per second (default 5 FPS)")
    claimed_agency: str = Field(default="CBI", description="Claimed enforcement agency e.g. CBI, Mumbai Police, Delhi Police")
    claimed_officer_name: Optional[str] = Field(default=None, description="Name claimed by caller")
    case_id: Optional[str] = Field(default=None, description="Associated KshemOS Case ID")
    save_to_evidence_vault: bool = Field(default=True, description="Whether to preserve in Evidence Vault under BNSS Section 35")
    notes: Optional[str] = None


class VideoForensicAnalysisResponse(BaseModel):
    analysis_id: str
    video_sha256: str
    duration_seconds: float
    total_frames_analyzed: int
    sampling_fps: float
    overall_synthetic_probability: float = Field(..., ge=0.0, le=1.0)
    risk_verdict: str = Field(..., description="CRITICAL_DIGITAL_ARREST_DEEPFAKE, SUSPICIOUS_SYNTHETIC_AVATAR, AUTHENTIC_CALL")
    gaze_pose_divergence_avg_deg: float
    collar_discontinuity_avg: float
    emblem_matching: EmblemTemplateMatchResult
    frames: List[VideoFrameAnomaly]
    statutory_bnss_notice: str
    vaulted_evidence_id: Optional[str] = None
    forensic_report_markdown: str
    created_at_iso: str


class VoiceHotlineStatsResponse(BaseModel):
    total_calls: int
    active_calls: int
    completed_calls: int
    languages_breakdown: Dict[str, int]
    authorities_flagged: int
    extortions_flagged: int
    reassurances_delivered: int
    sms_dispatched_count: int
    triage_incidents_logged: int


# ---------- Acoustic Syndicate Voiceprint Fingerprinting ----------

class VoiceprintFeatureExtractRequest(BaseModel):
    audio_base64: Optional[str] = Field(None, description="Base64 encoded raw audio bytes (WAV/PCM)")
    # Legacy field retained for callers that used the earlier audio_data name.
    audio_data: Optional[str] = Field(None, description="Legacy alias for audio_base64")
    sample_rate: int = Field(16000, description="Audio sampling rate in Hz")
    caller_phone: Optional[str] = Field(None, description="Reported incoming caller phone number")
    incident_id: Optional[str] = Field(None, description="Associated KshemOS incident ID")
    speaker_tag: Optional[str] = Field(None, description="Optional label for speaker segment")


class VoiceprintFeatureExtractResponse(BaseModel):
    embedding_dimension: int = 128
    acoustic_embedding: List[float] = Field(..., description="128-dimensional unit-normalized acoustic vector")
    l2_norm: float = Field(..., description="L2 norm of embedding (1.0 = normalized)")
    duration_seconds: float
    spectral_centroid_hz: float
    pitch_f0_median_hz: float
    jitter_local: float
    shimmer_local: float

    @property
    def embedding(self) -> List[float]:
        """Backward-compatible accessor for integrations using the earlier field name."""
        return self.acoustic_embedding


class VoiceprintMatchCase(BaseModel):
    case_id: str
    title: str
    date: str
    region: Optional[str] = None
    similarity_score: float


class VoiceprintMatchRequest(BaseModel):
    embedding: Optional[List[float]] = Field(None, description="128-dimensional acoustic embedding")
    audio_base64: Optional[str] = Field(None, description="Optional raw audio to extract embedding on the fly")
    caller_phone: Optional[str] = Field(None, description="Caller phone number to register or link")
    incident_id: Optional[str] = Field(None, description="Current incident ID")
    bank_account: Optional[str] = Field(None, description="Mule account demanded during call")
    location: Optional[str] = Field(None, description="Caller origin/geography claim")
    threshold: float = Field(0.85, description="Cosine similarity threshold for SAME_CALLER_SYNDICATE_OPERATOR")


class VoiceprintMatchResponse(BaseModel):
    is_repeat_speaker: bool
    classification: Literal["SAME_CALLER_SYNDICATE_OPERATOR", "NEW_UNINDEXED_SPEAKER"]
    match_confidence: float
    cosine_similarity: float
    threshold_applied: float
    matched_voiceprint_id: Optional[str] = None
    speaker_alias: Optional[str] = None
    syndicate_cluster_id: Optional[str] = None
    past_cases: List[VoiceprintMatchCase] = Field(default_factory=list)
    linked_phone_numbers: List[str] = Field(default_factory=list)
    linked_accounts: List[str] = Field(default_factory=list)
    linked_locations: List[str] = Field(default_factory=list)
    fraud_graph_cluster_node: Optional[str] = None
    officer_alert_summary: str


class VoiceClusterNodeResponse(BaseModel):
    cluster_id: str
    cluster_node_id: str
    speaker_alias: str
    classification: str
    match_confidence: float
    linked_phones: List[str]
    linked_accounts: List[str]
    linked_locations: List[str]
    incident_ids: List[str]


# ============================================================================
# Autonomous Conversational Honeypot Agent Models
# ============================================================================

class SyndicateHoneypotPersona(BaseModel):
    persona_id: str
    name: str
    age: int
    archetype: str
    tone: str
    city: str
    backstory: str
    initial_greeting: str


class HoneypotHarvestedMule(BaseModel):
    account_number: Optional[str] = None
    ifsc: Optional[str] = None
    bank_name: Optional[str] = None
    vpa: Optional[str] = None
    discovered_at_iso: str
    is_frozen: bool = False
    freeze_record_id: Optional[str] = None


class HoneypotHarvestedEntities(BaseModel):
    mule_accounts: List[HoneypotHarvestedMule] = Field(default_factory=list)
    crypto_wallets: List[Dict[str, str]] = Field(default_factory=list)
    apk_urls: List[str] = Field(default_factory=list)
    whatsapp_contacts: List[str] = Field(default_factory=list)
    telegram_handles: List[str] = Field(default_factory=list)
    telegram_links: List[str] = Field(default_factory=list)
    syndicate_keywords: List[str] = Field(default_factory=list)


class HoneypotMessage(BaseModel):
    message_id: str
    sender: Literal["SCAMMER", "HONEYPOT_AGENT", "SYSTEM"]
    text: str
    timestamp_iso: str
    extracted_indicators: Optional[Dict[str, Any]] = None
    intent_detected: Optional[str] = None
    persona_state: Optional[str] = None


class HoneypotSessionStartRequest(BaseModel):
    persona_id: Optional[str] = Field("EAGER_RETIREE_CITIZEN", description="Persona ID: EAGER_RETIREE_CITIZEN, COLLEGE_JOB_SEEKER, or CRYPTO_NOVICE_TRADER")
    platform: Optional[str] = Field("telegram", description="Target platform: telegram, whatsapp, sms, or web_dm")
    scammer_initial_message: Optional[str] = Field(None, description="Optional inbound message from scammer that triggered the honeypot")
    target_phone_or_handle: Optional[str] = Field(None, description="Scammer's phone number or Telegram handle")
    officer_badge: Optional[str] = Field("OFFICER-SYS", description="Deploying officer badge ID")


class HoneypotMessageRequest(BaseModel):
    session_id: str = Field(..., description="Active honeypot session identifier")
    scammer_message: str = Field(..., description="Message received from the scammer")


class HoneypotSessionResponse(BaseModel):
    session_id: str
    persona: SyndicateHoneypotPersona
    status: Literal["ACTIVE", "TARGETED_EXTRACTION", "HARVEST_COMPLETED", "TERMINATED"]
    current_state: str
    target_extraction_goal: str
    platform: str
    scammer_identifier: Optional[str] = None
    messages: List[HoneypotMessage] = Field(default_factory=list)
    harvested_entities: HoneypotHarvestedEntities
    total_indicators_harvested: int = 0
    incident_id: Optional[str] = None
    cluster_id: Optional[str] = None
    fraud_graph_nodes_injected: int = 0
    mule_freeze_candidates: List[HoneypotHarvestedMule] = Field(default_factory=list)
    officer_alert_summary: str


class HoneypotSessionSummary(BaseModel):
    session_id: str
    persona_name: str
    platform: str
    scammer_identifier: Optional[str]
    status: str
    current_state: str
    total_messages: int
    total_indicators_harvested: int
    incident_id: Optional[str]
    created_at_iso: str
    last_active_iso: str


class HoneypotFreezeMulesRequest(BaseModel):
    officer_badge_id: Optional[str] = "CYBER-INV-7749"
    officer_name: Optional[str] = "Inspector R. K. Sharma"
    police_station: Optional[str] = "Special Cyber Crime Police Station, Central District"

# ============================================================================
# TRAI TCCCPR SMS Header & DLT Template Spoofing Verifier Models
# ============================================================================

class SmsHeaderVerifyRequest(BaseModel):
    header: str = Field(..., description="SMS sender header e.g. AD-SBIINB, VK-HDFCBK, or 10-digit mobile number")
    message_body: str = Field(..., description="Full SMS message content for DLT template validation and URL scanning")
    received_timestamp: Optional[str] = Field(None, description="ISO timestamp when SMS was received")
    target_phone: Optional[str] = Field(None, description="Recipient phone number")


class UrlRedirectHop(BaseModel):
    hop_number: int
    url: str
    status_code: Optional[int] = None
    destination: str


class UnshortenedUrlTrace(BaseModel):
    original_short_url: str
    final_destination_url: str
    final_domain: str
    final_ip: Optional[str] = None
    redirect_count: int = 0
    redirect_chain: List[UrlRedirectHop] = Field(default_factory=list)
    is_threat_domain: bool = False
    is_legitimate_bank_domain: bool = False
    threat_summary: Optional[str] = None


class DltTemplateMatchResult(BaseModel):
    template_matched: bool
    template_id: Optional[str] = None
    principal_entity_id: Optional[str] = None
    principal_entity_name: Optional[str] = None
    template_category: Optional[Literal["TRANSACTIONAL", "SERVICE_IMPLICIT", "SERVICE_EXPLICIT", "PROMOTIONAL", "UNREGISTERED_TAMPERED"]] = None
    template_pattern: Optional[str] = None
    extracted_variables: Dict[str, str] = Field(default_factory=dict)
    tampering_detected: bool = False
    tampering_reason: Optional[str] = None


class SmsHeaderVerifyResponse(BaseModel):
    header_raw: str
    header_format_valid: bool
    is_personal_10_digit_sim: bool
    access_provider_code: Optional[str] = None
    access_provider_name: Optional[str] = None
    circle_code: Optional[str] = None
    circle_name: Optional[str] = None
    entity_header: Optional[str] = None
    dlt_registered: bool = False
    principal_entity_name: Optional[str] = None
    principal_entity_id: Optional[str] = None
    dlt_template_result: DltTemplateMatchResult
    unshortened_urls: List[UnshortenedUrlTrace] = Field(default_factory=list)
    classification: Literal[
        "DLT_COMPLIANT_AUTHENTIC",
        "ROGUE_PERSONAL_SIM_SMISHING",
        "CRITICAL_DLT_SPOOF_SMISHING",
        "DLT_TEMPLATE_MISMATCH_SPOOF",
        "SUSPICIOUS_UNREGISTERED_HEADER"
    ]
    tcccpr_2018_violation: bool
    tcccpr_statutory_reference: str
    risk_score: float
    risk_level: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW", "CLEAN"]
    advisory_recommendation: str
    mitigation_actions: List[str] = Field(default_factory=list)


class UrlUnshortenRequest(BaseModel):
    url: str = Field(..., description="Shortened URL to recursively resolve and trace")


class UrlUnshortenResponse(BaseModel):
    trace: UnshortenedUrlTrace

# =============================================================================
# CITIZEN DIGITAL SAFETY GUARDIAN BROWSER EXTENSION MODELS
# =============================================================================

class DeclarativeRuleAction(BaseModel):
    type: str = Field(default="block", description="Rule action type: block, redirect, allow")
    redirect: Optional[Dict[str, Any]] = None


class DeclarativeRuleCondition(BaseModel):
    urlFilter: str = Field(..., description="URL matching pattern e.g. ||sbi-netbanking-kyc-alert.top")
    resourceTypes: List[str] = Field(default_factory=lambda: ["main_frame", "sub_frame"])
    isUrlFilterCaseSensitive: bool = False


class DeclarativeNetRequestRule(BaseModel):
    id: int
    priority: int = 1
    action: DeclarativeRuleAction
    condition: DeclarativeRuleCondition


class ExtensionRulesResponse(BaseModel):
    extension_id: str = "kshemos-digital-safety-guardian"
    version: str = "1.0.0"
    compiled_at: int
    total_rules: int
    takedown_sources_count: int
    threat_mesh_sources_count: int
    rules: List[DeclarativeNetRequestRule]
    active_threat_domains: List[str]
    protected_bank_domains: List[str]


class PhishHeuristicEvaluationRequest(BaseModel):
    current_url: str
    current_hostname: str
    detected_form_fields: List[str] = Field(default_factory=list)
    page_title: Optional[str] = None
    has_card_pin: bool = False
    has_cvv: bool = False
    has_netbanking_password: bool = False
    has_aadhaar_otp: bool = False


class PhishHeuristicEvaluationResponse(BaseModel):
    is_phishing: bool
    risk_level: Literal["CRITICAL_PHISHING", "SUSPICIOUS_HIGH_RISK", "SAFE_VERIFIED"]
    warning_title: str
    warning_message: str
    detected_indicators: List[str]
    impersonated_brand: Optional[str] = None
    matched_takedown_notice_id: Optional[str] = None
    recommended_action: str
    killswitch_deep_link: str
 feat/727-privacy-request-management
 feat/727-privacy-request-management
 feat/727-privacy-request-management

 feat/726-evidence-integrity-dashboard
 feat/726-evidence-integrity-dashboard






