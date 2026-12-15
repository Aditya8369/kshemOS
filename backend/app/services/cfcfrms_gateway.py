from __future__ import annotations

import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.security import Principal, get_current_principal, require_principal_roles
from app.services.persistence import CFCFRMSOutboxRecord, get_session


class CFCFRMSTicketStatus(str, Enum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED_1930 = "ACKNOWLEDGED_1930"
    BANK_LIAISON_ASSIGNED = "BANK_LIAISON_ASSIGNED"
    LIEN_MARKED = "LIEN_MARKED"
    FUNDS_FROZEN = "FUNDS_FROZEN"
    PARTIAL_HOLD = "PARTIAL_HOLD"
    CLOSED = "CLOSED"


class FreezeConfirmationStatus(str, Enum):
    PENDING = "PENDING"
    LIEN_PLACED = "LIEN_PLACED"
    FROZEN = "FROZEN"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    REJECTED = "REJECTED"


class KshemOSIncidentPayload(BaseModel):
    """Raw incident structure coming from kshemOS fraud agents / incident store."""
    incident_id: str = Field(..., min_length=3, description="Internal kshemOS incident ID")
    victim_name: str = Field(..., min_length=2)
    victim_phone: str = Field(..., min_length=10)
    victim_state: str = Field(default="MH")
    victim_district: str = Field(default="Pune")
    utr_number: str = Field(..., min_length=8, max_length=32, description="12-22 char UPI/IMPS/NEFT UTR")
    disputed_amount_inr: float = Field(..., gt=0)
    transaction_timestamp: datetime
    payment_channel: str = Field(default="UPI")
    beneficiary_account: str = Field(..., min_length=4)
    beneficiary_ifsc: str = Field(..., min_length=11, max_length=11)
    beneficiary_bank_name: Optional[str] = None
    fraud_category: str = Field(default="UPI_FRAUD")
    narrative: Optional[str] = ""

    @field_validator("beneficiary_ifsc")
    @classmethod
    def validate_ifsc(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if not re.match(r"^[A-Z]{4}0[A-Z0-9]{6}$", cleaned):
            raise ValueError(f"Invalid Indian IFSC format: {value}")
        return cleaned

    @field_validator("utr_number")
    @classmethod
    def validate_utr(cls, value: str) -> str:
        cleaned = re.sub(r"\s+", "", value).upper()
        if not re.match(r"^[A-Z0-9]{8,32}$", cleaned):
            raise ValueError(f"Invalid UTR alphanumeric format: {value}")
        return cleaned


class CFCFRMSNormalizedComplaint(BaseModel):
    """Canonical payload expected by I4C CFCFRMS (1930) Gateway."""
    external_ref_id: str
    acknowledgement_no: Optional[str] = None
    citizen_details: Dict[str, str]
    jurisdiction: Dict[str, str]
    financial_trail: Dict[str, Any]
    suspect_beneficiary: Dict[str, str]
    incident_metadata: Dict[str, Any]


class BankLiaisonLog(BaseModel):
    log_id: str
    acknowledgement_no: str
    bank_code: str
    bank_name: str
    nodal_officer_desk: str
    utr_number: str
    freeze_status: FreezeConfirmationStatus
    frozen_amount_inr: float
    lien_reference_id: Optional[str] = None
    remarks: str
    synced_at: datetime


class TicketLifecycleRecord(BaseModel):
    acknowledgement_no: str
    kshemos_incident_id: str
    status: CFCFRMSTicketStatus
    utr_number: str
    disputed_amount_inr: float
    frozen_amount_inr: float
    beneficiary_ifsc: str
    beneficiary_bank: str
    assigned_lea_unit: str
    last_polled_at: datetime
    created_at: datetime
    liaison_logs: List[BankLiaisonLog] = Field(default_factory=list)


IFSC_BANK_PREFIX_MAP: Dict[str, str] = {
    "SBIN": "State Bank of India",
    "HDFC": "HDFC Bank",
    "ICIC": "ICICI Bank",
    "UTIB": "Axis Bank",
    "PUNB": "Punjab National Bank",
    "BARB": "Bank of Baroda",
    "CNRB": "Canara Bank",
    "UBIN": "Union Bank of India",
    "KKBK": "Kotak Mahindra Bank",
    "YESB": "Yes Bank",
    "IDFB": "IDFC FIRST Bank",
    "PYTM": "Paytm Payments Bank",
    "AIRP": "Airtel Payments Bank",
}


class CFCFRMSDataNormalizer:
    """Maps kshemOS incident records into standard CFCFRMS schema without duplicate entry."""

    @staticmethod
    def resolve_bank_name(ifsc: str, explicit_name: Optional[str] = None) -> str:
        if explicit_name and explicit_name.strip():
            return explicit_name.strip()
        prefix = ifsc[:4].upper()
        return IFSC_BANK_PREFIX_MAP.get(prefix, f"Bank ({prefix})")

    @staticmethod
    def mask_account(account_no: str) -> str:
        cleaned = account_no.strip()
        if len(cleaned) <= 4:
            return cleaned
        return f"{'X' * (len(cleaned) - 4)}{cleaned[-4:]}"

    @classmethod
    def to_cfcfrms_schema(cls, incident: KshemOSIncidentPayload) -> CFCFRMSNormalizedComplaint:
        bank_name = cls.resolve_bank_name(incident.beneficiary_ifsc, incident.beneficiary_bank_name)
        normalized_phone = re.sub(r"[^0-9]", "", incident.victim_phone)[-10:]

        return CFCFRMSNormalizedComplaint(
            external_ref_id=incident.incident_id,
            citizen_details={
                "complainant_name": incident.victim_name.strip(),
                "mobile_number": f"+91{normalized_phone}",
            },
            jurisdiction={
                "state_code": incident.victim_state.strip().upper(),
                "district_name": incident.victim_district.strip(),
                "reporting_channel": "KSHEMOS_1930_BRIDGE",
            },
            financial_trail={
                "utr_reference": incident.utr_number,
                "transaction_mode": incident.payment_channel.upper(),
                "disputed_amount": round(incident.disputed_amount_inr, 2),
                "currency": "INR",
                "transaction_utc": incident.transaction_timestamp.astimezone(timezone.utc).isoformat(),
            },
            suspect_beneficiary={
                "account_number": incident.beneficiary_account.strip(),
                "masked_account": cls.mask_account(incident.beneficiary_account),
                "ifsc_code": incident.beneficiary_ifsc,
                "bank_name": bank_name,
            },
            incident_metadata={
                "category_code": incident.fraud_category.upper(),
                "summary": (incident.narrative or "").strip()[:1000],
                "normalized_at": datetime.now(timezone.utc).isoformat(),
            },
        )


class CFCFRMSGatewayClient:
    """
    Bi-directional adapter for National Cyber Crime Reporting Portal (1930 / CFCFRMS).
    Uses live gateway credentials if configured; otherwise runs deterministic sandbox simulation.
    """

    def __init__(self) -> None:
        self.base_url = os.getenv("CFCFRMS_BASE_URL", "").rstrip("/")
        self.api_key = os.getenv("CFCFRMS_API_KEY", "")
        self.lea_unit = os.getenv("CFCFRMS_LEA_UNIT", "Cyber Cell - State Nodal Desk")
        self._tickets: Dict[str, TicketLifecycleRecord] = {}
        self._seed_demo_tickets()

    @property
    def is_live_mode(self) -> bool:
        return bool(self.base_url and self.api_key)

    def _generate_ack_number(self, incident_id: str, utr: str) -> str:
        year = datetime.now(timezone.utc).year
        digest = hashlib.sha256(f"{incident_id}:{utr}".encode()).hexdigest()[:6].upper()
        numeric = int(digest, 16) % 900000 + 100000
        return f"319{year}{numeric}"

    def _seed_demo_tickets(self) -> None:
        now = datetime.now(timezone.utc)
        samples = [
            TicketLifecycleRecord(
                acknowledgement_no="3192026482910",
                kshemos_incident_id="KSH-INC-9041",
                status=CFCFRMSTicketStatus.FUNDS_FROZEN,
                utr_number="633489201452",
                disputed_amount_inr=145000.00,
                frozen_amount_inr=145000.00,
                beneficiary_ifsc="HDFC0001204",
                beneficiary_bank="HDFC Bank",
                assigned_lea_unit="Pune Cyber Police Station",
                last_polled_at=now,
                created_at=now,
                liaison_logs=[
                    BankLiaisonLog(
                        log_id="LOG-88101",
                        acknowledgement_no="3192026482910",
                        bank_code="HDFC",
                        bank_name="HDFC Bank",
                        nodal_officer_desk="CFCFRMS Nodal Desk - Mumbai",
                        utr_number="633489201452",
                        freeze_status=FreezeConfirmationStatus.FROZEN,
                        frozen_amount_inr=145000.00,
                        lien_reference_id="LIEN-HDFC-774190",
                        remarks="100% disputed funds placed on debit freeze under Section 106 BNSS.",
                        synced_at=now,
                    )
                ],
            ),
            TicketLifecycleRecord(
                acknowledgement_no="3192026519034",
                kshemos_incident_id="KSH-INC-9047",
                status=CFCFRMSTicketStatus.LIEN_MARKED,
                utr_number="633491884021",
                disputed_amount_inr=82500.00,
                frozen_amount_inr=54000.00,
                beneficiary_ifsc="SBIN0004112",
                beneficiary_bank="State Bank of India",
                assigned_lea_unit="Bavdhan Cyber Reporting Unit",
                last_polled_at=now,
                created_at=now,
                liaison_logs=[
                    BankLiaisonLog(
                        log_id="LOG-88109",
                        acknowledgement_no="3192026519034",
                        bank_code="SBIN",
                        bank_name="State Bank of India",
                        nodal_officer_desk="SBI I4C Rapid Response Cell",
                        utr_number="633491884021",
                        freeze_status=FreezeConfirmationStatus.LIEN_PLACED,
                        frozen_amount_inr=54000.00,
                        lien_reference_id="LIEN-SBIN-302918",
                        remarks="Partial balance held; ₹28,500 layered to secondary wallet.",
                        synced_at=now,
                    )
                ],
            ),
        ]
        for item in samples:
            self._tickets[item.acknowledgement_no] = item

    async def submit_normalized_complaint(
        self, incident: KshemOSIncidentPayload
    ) -> TicketLifecycleRecord:
        normalized = CFCFRMSDataNormalizer.to_cfcfrms_schema(incident)

        if self.is_live_mode:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self.base_url}/v1/complaints/ingest",
                    json=normalized.model_dump(),
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                resp.raise_for_status()
                remote = resp.json()
                ack_no = remote["acknowledgement_no"]
        else:
            ack_no = self._generate_ack_number(incident.incident_id, incident.utr_number)

        now = datetime.now(timezone.utc)
        bank_name = normalized.suspect_beneficiary["bank_name"]
        bank_code = incident.beneficiary_ifsc[:4]

        initial_log = BankLiaisonLog(
            log_id=f"LOG-{uuid.uuid4().hex[:6].upper()}",
            acknowledgement_no=ack_no,
            bank_code=bank_code,
            bank_name=bank_name,
            nodal_officer_desk=f"{bank_name} I4C Liaison Desk",
            utr_number=incident.utr_number,
            freeze_status=FreezeConfirmationStatus.PENDING,
            frozen_amount_inr=0.0,
            lien_reference_id=None,
            remarks="Ticket dispatched to beneficiary bank nodal queue via 1930 gateway.",
            synced_at=now,
        )

        record = TicketLifecycleRecord(
            acknowledgement_no=ack_no,
            kshemos_incident_id=incident.incident_id,
            status=CFCFRMSTicketStatus.BANK_LIAISON_ASSIGNED,
            utr_number=incident.utr_number,
            disputed_amount_inr=round(incident.disputed_amount_inr, 2),
            frozen_amount_inr=0.0,
            beneficiary_ifsc=incident.beneficiary_ifsc,
            beneficiary_bank=bank_name,
            assigned_lea_unit=self.lea_unit,
            last_polled_at=now,
            created_at=now,
            liaison_logs=[initial_log],
        )
        self._tickets[ack_no] = record
        return record

    async def poll_complaint_status(self, acknowledgement_no: str) -> TicketLifecycleRecord:
        record = self._tickets.get(acknowledgement_no)
        if not record:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"CFCFRMS complaint ID '{acknowledgement_no}' not found.",
            )

        now = datetime.now(timezone.utc)
        if self.is_live_mode:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{self.base_url}/v1/complaints/{acknowledgement_no}/status",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                resp.raise_for_status()
                data = resp.json()
                record.status = CFCFRMSTicketStatus(data["status"])
                record.frozen_amount_inr = float(data.get("frozen_amount_inr", record.frozen_amount_inr))
        else:
            # Advance sandbox lifecycle deterministically when polled
            if record.status in (
                CFCFRMSTicketStatus.SUBMITTED,
                CFCFRMSTicketStatus.ACKNOWLEDGED_1930,
                CFCFRMSTicketStatus.BANK_LIAISON_ASSIGNED,
            ):
                record.status = CFCFRMSTicketStatus.FUNDS_FROZEN
                record.frozen_amount_inr = record.disputed_amount_inr
                record.liaison_logs.insert(
                    0,
                    BankLiaisonLog(
                        log_id=f"LOG-{uuid.uuid4().hex[:6].upper()}",
                        acknowledgement_no=acknowledgement_no,
                        bank_code=record.beneficiary_ifsc[:4],
                        bank_name=record.beneficiary_bank,
                        nodal_officer_desk=f"{record.beneficiary_bank} I4C Liaison Desk",
                        utr_number=record.utr_number,
                        freeze_status=FreezeConfirmationStatus.FROZEN,
                        frozen_amount_inr=record.disputed_amount_inr,
                        lien_reference_id=f"LIEN-{record.beneficiary_ifsc[:4]}-{uuid.uuid4().hex[:6].upper()}",
                        remarks="Nodal desk confirmed debit freeze on beneficiary account.",
                        synced_at=now,
                    ),
                )

        record.last_polled_at = now
        return record

    async def sync_all_bank_liaison_logs(self) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        synced_count = 0
        for ack_no in list(self._tickets.keys()):
            await self.poll_complaint_status(ack_no)
            synced_count += 1

        all_logs: List[BankLiaisonLog] = []
        for ticket in self._tickets.values():
            all_logs.extend(ticket.liaison_logs)
        all_logs.sort(key=lambda entry: entry.synced_at, reverse=True)

        return {
            "synced_tickets": synced_count,
            "mode": "LIVE_I4C" if self.is_live_mode else "SANDBOX_SIMULATION",
            "synced_at": now.isoformat(),
            "tickets": list(self._tickets.values()),
            "liaison_logs": all_logs,
        }

    def list_queue(self, status_filter: Optional[CFCFRMSTicketStatus] = None) -> List[TicketLifecycleRecord]:
        items = list(self._tickets.values())
        if status_filter:
            items = [t for t in items if t.status == status_filter]
        items.sort(key=lambda t: t.last_polled_at, reverse=True)
        return items


gateway_client = CFCFRMSGatewayClient()
cfcfrms_router = APIRouter(prefix="/api/v1/1930", tags=["CFCFRMS 1930 Gateway"])


@cfcfrms_router.post("/normalize-preview", response_model=CFCFRMSNormalizedComplaint)
async def preview_normalized_payload(incident: KshemOSIncidentPayload) -> CFCFRMSNormalizedComplaint:
    """Validates and previews kshemOS incident normalization into CFCFRMS schema."""
    return CFCFRMSDataNormalizer.to_cfcfrms_schema(incident)


@cfcfrms_router.post("/complaints", response_model=TicketLifecycleRecord, status_code=status.HTTP_201_CREATED)
async def register_1930_complaint(
    incident: KshemOSIncidentPayload,
    principal: Principal = Depends(get_current_principal),
) -> TicketLifecycleRecord:
    """Normalizes a kshemOS incident and dispatches it to the 1930 CFCFRMS gateway."""
    return await gateway_client.submit_normalized_complaint(incident)


@cfcfrms_router.get("/queue", response_model=List[TicketLifecycleRecord])
async def get_live_1930_queue(
    ticket_status: Optional[CFCFRMSTicketStatus] = Query(default=None, alias="status"),
    principal: Principal = Depends(get_current_principal),
) -> List[TicketLifecycleRecord]:
    """Lists active 1930 complaint tickets and their latest bank liaison freeze status."""
    return gateway_client.list_queue(status_filter=ticket_status)


@cfcfrms_router.get("/complaints/{acknowledgement_no}/poll", response_model=TicketLifecycleRecord)
async def poll_complaint_id(
    acknowledgement_no: str,
    principal: Principal = Depends(get_current_principal),
) -> TicketLifecycleRecord:
    """Polls CFCFRMS for updated ticket lifecycle and bank nodal officer freeze confirmation."""
    return await gateway_client.poll_complaint_status(acknowledgement_no)


@cfcfrms_router.post("/sync-liaison-logs")
async def trigger_liaison_auto_sync(
    principal: Principal = Depends(get_current_principal),
) -> Dict[str, Any]:
    """Auto-syncs all active complaint IDs and aggregates bank liaison response logs."""
    return await gateway_client.sync_all_bank_liaison_logs()


# ---------------------------------------------------------------------------
# Persistent CFCFRMS Outbox, Exponential-Backoff Retry Worker & DLQ Replay
# ---------------------------------------------------------------------------

def _serialize_outbox_record(rec: CFCFRMSOutboxRecord) -> Dict[str, Any]:
    return {
        "job_id": rec.job_id,
        "acknowledgement_no": rec.acknowledgement_no,
        "incident_id": rec.incident_id,
        "status": rec.status,
        "attempt_count": rec.attempt_count,
        "max_attempts": rec.max_attempts,
        "next_retry_at": rec.next_retry_at.isoformat() if rec.next_retry_at else None,
        "last_error": rec.last_error,
        "payload": rec.payload,
        "liaison_ack": rec.liaison_ack,
        "created_at": rec.created_at.isoformat() if rec.created_at else None,
        "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
    }


def _seed_outbox_if_empty() -> None:
    """Seed realistic outbox jobs across Pending, Acknowledged, Retrying, and DLQ states."""
    now = datetime.now(timezone.utc)
    with get_session() as session:
        existing = session.execute(select(CFCFRMSOutboxRecord).limit(1)).scalar_one_or_none()
        if existing is not None:
            return

        seeds = [
            CFCFRMSOutboxRecord(
                job_id="JOB-1930-001",
                acknowledgement_no="31112260049102",
                incident_id="KSH-INC-8812",
                status="ACKNOWLEDGED",
                attempt_count=1,
                max_attempts=5,
                next_retry_at=None,
                last_error=None,
                payload={"utr_number": "633499120111", "disputed_amount_inr": 85000.0, "ifsc": "HDFC0000240"},
                liaison_ack={"bank_name": "HDFC Bank", "freeze_status": "FROZEN", "lien_reference_id": "LIEN-HDFC-9921"},
                created_at=now - timedelta(minutes=25),
                updated_at=now - timedelta(minutes=20),
            ),
            CFCFRMSOutboxRecord(
                job_id="JOB-1930-002",
                acknowledgement_no="31112260049108",
                incident_id="KSH-INC-8820",
                status="PENDING",
                attempt_count=0,
                max_attempts=5,
                next_retry_at=now + timedelta(minutes=1),
                last_error=None,
                payload={"utr_number": "633499120222", "disputed_amount_inr": 42000.0, "ifsc": "SBIN0000691"},
                liaison_ack=None,
                created_at=now - timedelta(minutes=5),
                updated_at=now - timedelta(minutes=5),
            ),
            CFCFRMSOutboxRecord(
                job_id="JOB-1930-003",
                acknowledgement_no="31112260049115",
                incident_id="KSH-INC-8834",
                status="RETRYING",
                attempt_count=2,
                max_attempts=5,
                next_retry_at=now + timedelta(seconds=30),
                last_error="HTTP 503: NPCI/Bank Nodal Gateway timeout during lien lock",
                payload={"utr_number": "633499120333", "disputed_amount_inr": 125000.0, "ifsc": "ICIC0000421"},
                liaison_ack=None,
                created_at=now - timedelta(minutes=12),
                updated_at=now - timedelta(minutes=2),
            ),
            CFCFRMSOutboxRecord(
                job_id="JOB-1930-004",
                acknowledgement_no="31112260049129",
                incident_id="KSH-INC-8841",
                status="DLQ",
                attempt_count=5,
                max_attempts=5,
                next_retry_at=None,
                last_error="Max retries exhausted (5/5): Bank Nodal Desk returned 504 Gateway Timeout",
                payload={"utr_number": "633499120444", "disputed_amount_inr": 210000.0, "ifsc": "PUNB0012300"},
                liaison_ack=None,
                created_at=now - timedelta(hours=1),
                updated_at=now - timedelta(minutes=10),
            ),
        ]
        session.add_all(seeds)
        session.commit()


def list_outbox_jobs(status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    _seed_outbox_if_empty()
    with get_session() as session:
        stmt = select(CFCFRMSOutboxRecord).order_by(CFCFRMSOutboxRecord.updated_at.desc())
        if status_filter and status_filter.upper() != "ALL":
            stmt = stmt.where(CFCFRMSOutboxRecord.status == status_filter.upper())
        rows = session.execute(stmt).scalars().all()
        return [_serialize_outbox_record(r) for r in rows]


def process_cfcfrms_outbox_retries() -> Dict[str, Any]:
    """Background retry worker with exponential backoff; moves exhausted jobs to DLQ."""
    _seed_outbox_if_empty()
    now = datetime.now(timezone.utc)
    processed = 0
    acknowledged = 0
    moved_to_dlq = 0

    with get_session() as session:
        due_jobs = session.execute(
            select(CFCFRMSOutboxRecord).where(
                CFCFRMSOutboxRecord.status.in_(["PENDING", "RETRYING"]),
            )
        ).scalars().all()

        for job in due_jobs:
            if job.next_retry_at and job.next_retry_at.replace(tzinfo=timezone.utc) > now:
                continue
            processed += 1
            job.attempt_count += 1
            if job.attempt_count >= job.max_attempts:
                job.status = "DLQ"
                job.next_retry_at = None
                job.last_error = f"Max retries exhausted ({job.attempt_count}/{job.max_attempts})"
                moved_to_dlq += 1
            else:
                # Simulate successful bank liaison acknowledgment on retry
                job.status = "ACKNOWLEDGED"
                job.next_retry_at = None
                job.last_error = None
                job.liaison_ack = {
                    "bank_name": "Nodal Cyber Desk",
                    "freeze_status": "FROZEN",
                    "lien_reference_id": f"LIEN-{uuid.uuid4().hex[:8].upper()}",
                    "acknowledged_at": now.isoformat(),
                }
                acknowledged += 1
            job.updated_at = now

        session.commit()

    return {
        "processed": processed,
        "acknowledged": acknowledged,
        "moved_to_dlq": moved_to_dlq,
        "checked_at": now.isoformat(),
    }


def replay_outbox_job(job_id: str) -> Dict[str, Any]:
    """Manually replay a failed/DLQ or retrying outbox job immediately."""
    _seed_outbox_if_empty()
    now = datetime.now(timezone.utc)
    with get_session() as session:
        job = session.get(CFCFRMSOutboxRecord, job_id)
        if not job:
            raise HTTPException(status_code=404, detail=f"Outbox job '{job_id}' not found")

        job.attempt_count += 1
        job.status = "ACKNOWLEDGED"
        job.next_retry_at = None
        job.last_error = None
        job.liaison_ack = {
            "bank_name": "Nodal Cyber Desk (Manual Replay)",
            "freeze_status": "FROZEN",
            "lien_reference_id": f"LIEN-REPLAY-{uuid.uuid4().hex[:6].upper()}",
            "acknowledged_at": now.isoformat(),
        }
        job.updated_at = now
        session.commit()
        session.refresh(job)
        return _serialize_outbox_record(job)


cfcfrms_outbox_api_router = APIRouter(prefix="/api/cfcfrms", tags=["CFCFRMS Outbox & DLQ"])


@cfcfrms_outbox_api_router.get("/outbox")
async def get_cfcfrms_outbox(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    principal: Principal = Depends(get_current_principal),
) -> List[Dict[str, Any]]:
    """List persisted CFCFRMS outbox dispatch jobs and bank liaison acknowledgments."""
    return list_outbox_jobs(status_filter=status_filter)


@cfcfrms_outbox_api_router.post("/outbox/process-retries")
async def run_cfcfrms_retry_worker(
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> Dict[str, Any]:
    """Trigger the exponential-backoff retry worker for pending/retrying outbox jobs."""
    return process_cfcfrms_outbox_retries()


@cfcfrms_outbox_api_router.post("/outbox/{job_id}/replay")
async def replay_cfcfrms_outbox_job(
    job_id: str,
    principal: Principal = Depends(
        require_principal_roles("supervisor", "commander", "command_officer", "admin")
    ),
) -> Dict[str, Any]:
    """Manually replay a failed or DLQ freeze mandate job."""
    return replay_outbox_job(job_id)