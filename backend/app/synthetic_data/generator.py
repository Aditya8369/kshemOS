from __future__ import annotations

import hashlib
import json
import math
import os
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import (
    CitizenReportRequest,
    CustodialActionRequest,
    EvidenceIngestRequest,
    EvidenceItem,
    Incident,
    IncidentCreateRequest,
    GraphEdgeExplanation,
    RFC3161Token,
    UtrTransactionItem,
)
from . import GENERATOR_VERSION, SCHEMA_VERSION
from .privacy import validate_dataset


class FixtureConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seed: int = 448
    size: int = Field(default=12, ge=1, le=10000)
    language: Literal["en", "hi", "bn", "ta"] = "en"
    region: Literal["Delhi", "Mumbai", "Kolkata", "Chennai", "Pune"] = "Delhi"
    severity_distribution: dict[str, float] = Field(
        default_factory=lambda: {"low": 0.25, "medium": 0.4, "high": 0.25, "critical": 0.1}
    )
    workflow_distribution: dict[str, float] = Field(
        default_factory=lambda: {"new": 0.3, "triaged": 0.2, "in_progress": 0.25, "escalated": 0.1, "resolved": 0.15}
    )
    scenarios: list[Literal["duplicate_reports", "delayed_notifications", "suspicious_transactions", "incomplete_evidence"]] = Field(
        default_factory=lambda: ["duplicate_reports", "delayed_notifications", "suspicious_transactions", "incomplete_evidence"]
    )

    @staticmethod
    def _check_distribution(value: dict[str, float], allowed: set[str]) -> None:
        if not value or set(value) - allowed or any(not math.isfinite(v) or v < 0 for v in value.values()):
            raise ValueError("Distribution contains unsupported keys or negative weights")
        if abs(sum(value.values()) - 1.0) > 1e-6:
            raise ValueError("Distribution weights must sum to 1.0")

    @model_validator(mode="after")
    def validate_distributions(self):
        self._check_distribution(self.severity_distribution, {"low", "medium", "high", "critical"})
        self._check_distribution(self.workflow_distribution, {"new", "triaged", "in_progress", "escalated", "resolved"})
        if len(set(self.scenarios)) != len(self.scenarios):
            raise ValueError("Scenario names must be unique")
        return self


class SyntheticCitizen(BaseModel):
    id: str
    name: str
    email: str
    phone: str
    address: str
    language: str


class SyntheticIncident(BaseModel):
    id: str
    citizen_id: str
    category: Literal["scam_call", "counterfeit", "fraud_tx", "other"]
    description: str
    region: str
    severity: Literal["low", "medium", "high", "critical"]
    status: Literal["new", "triaged", "in_progress", "escalated", "resolved"]
    opened_at: datetime
    report_ids: list[str]


class SyntheticTransaction(BaseModel):
    id: str
    incident_id: str
    account_reference: str
    amount_minor: int = Field(ge=100, le=500000)
    currency: Literal["INR"] = "INR"
    occurred_at: datetime
    sequence: int = Field(ge=1)


class SyntheticReport(BaseModel):
    id: str
    incident_id: str
    citizen_id: str
    submitted_at: datetime
    is_duplicate: bool = False


class SyntheticEvidence(BaseModel):
    id: str
    incident_id: str
    media_type: Literal["image", "document", "audio"]
    checksum: str
    captured_at: datetime
    metadata_complete: bool


class SyntheticAnalystAction(BaseModel):
    id: str
    incident_id: str
    action: Literal["opened", "reviewed", "escalated", "resolved"]
    actor_reference: str
    occurred_at: datetime


class SyntheticNotification(BaseModel):
    id: str
    incident_id: str
    channel: Literal["in_app", "email"]
    status: Literal["delivered", "delayed"]
    scheduled_at: datetime
    delivered_at: datetime
    delay_minutes: int = Field(ge=0)


class SyntheticGraphNode(BaseModel):
    id: str
    account_reference: str


class SyntheticGraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relationship_type: Literal["SHARED_DEVICE", "TRANSACTED_WITH"]
    source_signal: str
    observed_at: datetime
    confidence: float = Field(ge=0, le=1)
    provenance: Literal["synthetic"] = "synthetic"
    annotation: str


FIRST_NAMES = ("Aarav", "Mira", "Ishaan", "Tara", "Kabir", "Anaya", "Dev", "Ira")
LAST_NAMES = ("Example", "Sample", "Fiction", "Demo", "Test", "Mock")
CATEGORIES = ("scam_call", "counterfeit", "fraud_tx", "other")
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "bn": "Bengali", "ta": "Tamil"}
CITY_TO_OPERATIONAL_REGION = {"Delhi": "Central Zone", "Mumbai": "West Zone", "Kolkata": "East Zone", "Chennai": "South Zone", "Pune": "West Zone"}


def _epoch_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def validate_relationships(dataset: dict) -> None:
    required = {"citizens", "incidents", "transactions", "reports", "evidence", "analyst_actions", "notifications", "graph_nodes", "graph_edges"}
    if not required.issubset(dataset):
        raise ValueError("Dataset is missing one or more required collections")
    citizens = {item["id"] for item in dataset["citizens"]}
    incidents = {item["id"] for item in dataset["incidents"]}
    if len(citizens) != len(dataset["citizens"]) or len(incidents) != len(dataset["incidents"]):
        raise ValueError("Duplicate citizen or incident identifiers")
    for incident in dataset["incidents"]:
        if incident["citizen_id"] not in citizens:
            raise ValueError("Incident references an unknown citizen")
        expected_reports = {item["id"] for item in dataset["reports"] if item["incident_id"] == incident["id"]}
        if set(incident["report_ids"]) != expected_reports:
            raise ValueError("Incident report references are inconsistent")
    for item in dataset["reports"]:
        if item["incident_id"] not in incidents or item["citizen_id"] not in citizens:
            raise ValueError("Report contains an unknown incident or citizen reference")
    for collection in ("transactions", "evidence", "analyst_actions", "notifications"):
        for item in dataset[collection]:
            if item["incident_id"] not in incidents:
                raise ValueError(f"{collection} contains an unknown incident reference")
    for collection in ("transactions", "reports", "evidence", "analyst_actions", "notifications", "graph_nodes", "graph_edges"):
        ids = [item["id"] for item in dataset[collection]]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{collection} contains duplicate identifiers")
    account_refs = {item["account_reference"] for item in dataset["graph_nodes"]}
    transaction_refs = {item["account_reference"] for item in dataset["transactions"]}
    if account_refs != transaction_refs or len(account_refs) != len(dataset["graph_nodes"]):
        raise ValueError("Graph nodes and transaction account references are inconsistent")
    transactions_by_incident = {}
    for transaction in dataset["transactions"]:
        transactions_by_incident.setdefault(transaction["incident_id"], []).append(transaction)
    for history in transactions_by_incident.values():
        history.sort(key=lambda item: item["sequence"])
        if [item["sequence"] for item in history] != list(range(1, len(history) + 1)):
            raise ValueError("Transaction sequence numbers must be contiguous from one")
        if any(history[index]["occurred_at"] > history[index + 1]["occurred_at"] for index in range(len(history) - 1)):
            raise ValueError("Transaction history timestamps must be chronological")
    graph_node_ids = {item["id"] for item in dataset["graph_nodes"]}
    for edge in dataset["graph_edges"]:
        if edge["source"] not in graph_node_ids or edge["target"] not in graph_node_ids or edge["source"] == edge["target"]:
            raise ValueError("Graph edge contains an invalid node reference")


def _validate_application_contracts(dataset: dict) -> dict:
    """Validate generated records against the real backend request/response models."""
    payloads = {
        "citizen_reports": [],
        "incident_creates": [],
        "incidents": [],
        "transactions": [],
        "evidence_ingests": [],
        "evidence_items": [],
        "analyst_actions": [],
        "graph_edges": [],
    }
    citizens_by_id = {item["id"]: item for item in dataset["citizens"]}
    incidents_by_id = {item["id"]: item for item in dataset["incidents"]}
    for report_record in dataset["reports"]:
        citizen = citizens_by_id[report_record["citizen_id"]]
        incident = incidents_by_id[report_record["incident_id"]]
        report = CitizenReportRequest.model_validate({
            "reporter_name": citizen["name"],
            "language": citizen["language"],
            "category": incident["category"],
            "description": incident["description"],
            "region": citizen["address"].split(",")[-1].strip(),
        })
        payloads["citizen_reports"].append(report.model_dump(mode="json"))

    incident_by_id = {}
    for record in dataset["incidents"]:
        report_id = record["report_ids"][0]
        create_request = IncidentCreateRequest.model_validate({
            "category": record["category"],
            "description": record["description"],
            "region": record["region"],
            "report_id": report_id,
            "linked_account": f"TEST-ACCT-{record['id'][-5:]}",
        })
        payloads["incident_creates"].append(create_request.model_dump(mode="json"))
        created_at = _epoch_ms(datetime.fromisoformat(record["opened_at"]))
        incident_payload = Incident.model_validate({
            "id": record["id"],
            "report_id": report_id,
            "title": f"Synthetic incident {record['id']}",
            "description": record["description"],
            "category": record["category"],
            "severity": record["severity"],
            "previous_severity": None,
            "region": record["region"],
            "status": record["status"],
            "assigned_to": None,
            "linked_account": f"TEST-ACCT-{record['id'][-5:]}",
            "opened_at": created_at,
            "first_response_at": created_at + 60000 if record["status"] != "new" else None,
            "resolved_at": created_at + 3600000 if record["status"] == "resolved" else None,
            "updated_at": created_at,
            "version": 1,
            "notes": [],
            "voiceprint_match": None,
        })
        payloads["incidents"].append(incident_payload.model_dump(mode="json"))
        incident_by_id[record["id"]] = record

    for transaction in dataset["transactions"]:
        amount = transaction["amount_minor"] / 100
        timestamp = datetime.fromisoformat(transaction["occurred_at"]).astimezone(timezone(timedelta(hours=5, minutes=30))).isoformat()
        validated = UtrTransactionItem.model_validate({
            "utr_number": transaction["id"],
            "amount_inr": amount,
            "timestamp_ist": timestamp,
            "remitter_account": transaction["account_reference"],
            "beneficiary_ifsc": "TEST-IFSC-NOT-VALID",
            "beneficiary_account": transaction["account_reference"],
            "beneficiary_bank_name": "Synthetic Test Bank",
        })
        payloads["transactions"].append(validated.model_dump(mode="json"))

    for evidence in dataset["evidence"]:
        incident = incident_by_id[evidence["incident_id"]]
        digest = evidence["checksum"]
        captured = datetime.fromisoformat(evidence["captured_at"])
        captured_ms = _epoch_ms(captured)
        evidence_content = f"SYNTHETIC-EVIDENCE:{evidence['id']}"
        ingest = EvidenceIngestRequest.model_validate({
            "case_number": f"TEST-CASE-{incident['id'][-5:]}",
            "case_id": f"TEST-CASE-{incident['id'][-5:]}",
            "incident_id": evidence["incident_id"],
            "title": f"Synthetic {evidence['media_type']} evidence",
            "file_name": f"{evidence['id']}.{ {'image':'png','document':'txt','audio':'wav'}[evidence['media_type']] }",
            "raw_payload_content": evidence_content,
            "sha256_hash": digest,
            "officer_badge_id": "SYN-ANALYST-01",
            "officer_name": "Synthetic Analyst",
            "crime_category": incident["category"],
            "evidence_type": evidence["media_type"],
            "source": "synthetic_fixture",
            "metadata": {"synthetic": True, "metadata_complete": evidence["metadata_complete"]},
        })
        payloads["evidence_ingests"].append(ingest.model_dump(mode="json"))
        token = RFC3161Token.model_validate({
            "serial_number": f"SYN-TSA-{evidence['id']}",
            "timestamp": captured_ms,
            "tsa_authority": "Synthetic Test Timestamp Authority",
            "hash_algorithm": "SHA-256",
            "digest_algorithm": "SHA-256",
            "digest_value": digest,
            "timestamp_iso": captured.isoformat(),
            "is_hardware_tsa": False,
            "is_offline_fallback": True,
            "verification_status": "SYNTHETIC_NOT_VERIFIED",
        })
        item = EvidenceItem.model_validate({
            "id": evidence["id"],
            "case_number": f"TEST-CASE-{incident['id'][-5:]}",
            "case_id": f"TEST-CASE-{incident['id'][-5:]}",
            "incident_id": evidence["incident_id"],
            "title": f"Synthetic {evidence['media_type']} evidence",
            "file_name": f"{evidence['id']}.{ {'image':'png','document':'txt','audio':'wav'}[evidence['media_type']] }",
            "mime_type": {"image": "image/png", "document": "text/plain", "audio": "audio/wav"}[evidence["media_type"]],
            "file_size_bytes": len(evidence_content.encode("utf-8")),
            "sha256_fingerprint": digest,
            "sha256_hash": digest,
            "rfc3161_token": token.model_dump(mode="json"),
            "ingested_at": captured_ms,
            "ingested_by_badge": "SYN-ANALYST-01",
            "ingested_by": "SYN-ANALYST-01",
            "crime_category": incident["category"],
            "category": incident["category"],
            "description": "Synthetic evidence metadata only; no source media is included.",
            "evidence_type": evidence["media_type"],
            "source": "synthetic_fixture",
            "status": "synthetic_unverified",
            "custodial_status": "synthetic_unverified",
            "statutory_retention_years": 1,
            "retention_expiration_at": captured_ms + 365 * 86400000,
            "retention_days": 365,
            "retention_until": captured_ms + 365 * 86400000,
            "tags": ["synthetic", "test-fixture"],
            "metadata": {"synthetic": True, "metadata_complete": evidence["metadata_complete"]},
        })
        payloads["evidence_items"].append(item.model_dump(mode="json"))

    for edge in dataset["graph_edges"]:
        validated_edge = GraphEdgeExplanation.model_validate({
            "edge_id": edge["id"],
            "source": edge["source"],
            "target": edge["target"],
            "relationship_type": edge["relationship_type"],
            "source_signal": edge["source_signal"],
            "observed_at": edge["observed_at"],
            "confidence": edge["confidence"],
            "provenance": edge["provenance"],
            "annotation": edge["annotation"],
        })
        payloads["graph_edges"].append(validated_edge.model_dump(mode="json"))

    for action in dataset["analyst_actions"]:
        validated = CustodialActionRequest.model_validate({
            "action": action["action"].upper(),
            "officer_badge_id": action["actor_reference"],
            "officer_name": "Synthetic Analyst",
            "client_ip": "192.0.2.10",
            "details": f"Synthetic analyst action {action['id']}; not an operational audit event.",
        })
        payloads["analyst_actions"].append(validated.model_dump(mode="json"))
    return payloads


def _require_synthetic_environment() -> None:
    environment = os.getenv("KSHEMOS_ENVIRONMENT", "").lower()
    enabled = os.getenv("KSHEMOS_ALLOW_SYNTHETIC_DATA", "").lower() in {"1", "true", "yes"}
    if environment not in {"development", "dev", "test", "local"} or not enabled:
        raise RuntimeError("Synthetic fixture generation/loading is disabled outside explicitly enabled development/test environments")


def generate_dataset(config: FixtureConfig | dict) -> dict:
    _require_synthetic_environment()
    cfg = config if isinstance(config, FixtureConfig) else FixtureConfig.model_validate(config)
    rng = random.Random(cfg.seed)
    base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    citizens, incidents, transactions, reports, evidence, actions, notifications = [], [], [], [], [], [], []
    for index in range(cfg.size):
        suffix = f"{index + 1:05d}"
        citizen_id, incident_id = f"SYN-CIT-{suffix}", f"SYN-INC-{suffix}"
        created = base_time + timedelta(minutes=index * 17)
        citizen = SyntheticCitizen(
            id=citizen_id,
            name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}-{suffix}",
            email=f"citizen-{suffix}@example.invalid",
            phone=f"TEST-PHONE-{suffix}",
            address=f"{100 + index} Example Lane, Fictional Test District, {cfg.region}",
            language=LANGUAGE_NAMES[cfg.language],
        )
        report_ids = [f"SYN-RPT-{suffix}-1"]
        if "duplicate_reports" in cfg.scenarios and index % 5 == 0:
            report_ids.append(f"SYN-RPT-{suffix}-2")
        severity = rng.choices(list(cfg.severity_distribution), weights=list(cfg.severity_distribution.values()))[0]
        status = rng.choices(list(cfg.workflow_distribution), weights=list(cfg.workflow_distribution.values()))[0]
        incident = SyntheticIncident(
            id=incident_id, citizen_id=citizen_id, category=rng.choice(CATEGORIES),
            description=f"Synthetic training scenario {suffix}; not a real complaint or threat report.",
            region=CITY_TO_OPERATIONAL_REGION[cfg.region], severity=severity, status=status, opened_at=created, report_ids=report_ids,
        )
        citizens.append(citizen.model_dump(mode="json"))
        incidents.append(incident.model_dump(mode="json"))
        for report_index, report_id in enumerate(report_ids):
            reports.append(SyntheticReport(
                id=report_id, incident_id=incident_id, citizen_id=citizen_id,
                submitted_at=created + timedelta(minutes=report_index * 3), is_duplicate=report_index > 0,
            ).model_dump(mode="json"))
        transaction_count = 2 if "suspicious_transactions" in cfg.scenarios and index % 4 == 0 else 1
        for sequence in range(transaction_count):
            transactions.append(SyntheticTransaction(
                id=f"SYN-TXN-{suffix}-{sequence + 1}", incident_id=incident_id,
                account_reference=f"TEST-ACCT-{suffix}", amount_minor=rng.randint(5000, 250000),
                occurred_at=created + timedelta(minutes=sequence * 2), sequence=sequence + 1,
            ).model_dump(mode="json"))
        notification_scheduled = created + timedelta(minutes=5)
        notification_delay = 90 if "delayed_notifications" in cfg.scenarios and index % 3 == 0 else 1
        notifications.append(SyntheticNotification(
            id=f"SYN-NOT-{suffix}", incident_id=incident_id, channel="in_app",
            status="delayed" if notification_delay > 1 else "delivered",
            scheduled_at=notification_scheduled,
            delivered_at=notification_scheduled + timedelta(minutes=notification_delay),
            delay_minutes=notification_delay,
        ).model_dump(mode="json"))
        evidence.append(SyntheticEvidence(
            id=f"SYN-EVD-{suffix}", incident_id=incident_id,
            media_type=rng.choice(["image", "document", "audio"]),
            checksum=hashlib.sha256(f"SYNTHETIC-EVIDENCE:SYN-EVD-{suffix}".encode()).hexdigest(),
            captured_at=created + timedelta(minutes=5),
            metadata_complete=not ("incomplete_evidence" in cfg.scenarios and index % 6 == 0),
        ).model_dump(mode="json"))
        action_names = ["opened", "reviewed"]
        if status in {"in_progress", "escalated", "resolved"}:
            action_names.append("escalated")
        if status == "resolved":
            action_names.append("resolved")
        for action_index, action_name in enumerate(action_names):
            delay = 90 if "delayed_notifications" in cfg.scenarios and index % 3 == 0 else 10
            action_time = created + timedelta(minutes=action_index * delay)
            actions.append(SyntheticAnalystAction(
                id=f"SYN-ACT-{suffix}-{action_index + 1}", incident_id=incident_id,
                action=action_name, actor_reference=f"SYN-ANALYST-{(index % 4) + 1:02d}",
                occurred_at=action_time,
            ).model_dump(mode="json"))

    graph_nodes = [
        SyntheticGraphNode(id=f"SYN-NODE-{index + 1:05d}", account_reference=f"TEST-ACCT-{index + 1:05d}").model_dump(mode="json")
        for index in range(cfg.size)
    ]
    graph_edges = []
    for index in range(0, cfg.size - 1, 3):
        left = f"SYN-NODE-{index + 1:05d}"
        right = f"SYN-NODE-{index + 2:05d}"
        relationship = "SHARED_DEVICE" if index % 2 == 0 else "TRANSACTED_WITH"
        graph_edges.append(SyntheticGraphEdge(
            id=f"SYN-EDGE-{index + 1:05d}",
            source=left,
            target=right,
            relationship_type=relationship,
            source_signal="synthetic_device_link" if relationship == "SHARED_DEVICE" else "synthetic_transaction_link",
            observed_at=base_time + timedelta(minutes=index * 17 + 6),
            confidence=round(rng.uniform(0.55, 0.95), 3),
            annotation="Synthetic graph relationship for testing only; not an investigative finding.",
        ).model_dump(mode="json"))
    dataset = {
        "citizens": citizens, "incidents": incidents, "transactions": transactions,
        "reports": reports, "evidence": evidence, "analyst_actions": actions,
        "notifications": notifications, "graph_nodes": graph_nodes, "graph_edges": graph_edges,
    }
    for collection, schema in (
        ("citizens", SyntheticCitizen), ("incidents", SyntheticIncident),
        ("transactions", SyntheticTransaction), ("reports", SyntheticReport),
        ("evidence", SyntheticEvidence), ("analyst_actions", SyntheticAnalystAction),
        ("notifications", SyntheticNotification), ("graph_nodes", SyntheticGraphNode),
        ("graph_edges", SyntheticGraphEdge),
    ):
        dataset[collection] = [schema.model_validate(item).model_dump(mode="json") for item in dataset[collection]]
    validate_relationships(dataset)
    blocked_identifiers = set(filter(None, os.getenv("KSHEMOS_SYNTHETIC_BLOCKLIST", "").splitlines()))
    validate_dataset(dataset, blocked_identifiers)
    application_payloads = _validate_application_contracts(dataset)
    manifest = {
        "generator_version": GENERATOR_VERSION,
        "seed": cfg.seed,
        "schema_version": SCHEMA_VERSION,
        "configuration": cfg.model_dump(),
        "record_counts": {key: len(value) for key, value in dataset.items()},
        "application_payload_counts": {key: len(value) for key, value in application_payloads.items()},
        "synthetic_only": True,
        "warning": "Synthetic data only. Not evidence, a real complaint, or a verified threat report.",
    }
    return {"manifest": manifest, "data": dataset, "application_payloads": application_payloads}


def write_dataset(bundle: dict, destination: Path) -> None:
    _require_synthetic_environment()
    destination = destination.resolve()
    if destination.exists() and any(destination.iterdir()):
        marker = destination / ".kshemos-synthetic-fixtures"
        if not marker.is_file() or marker.read_text(encoding="utf-8") != "synthetic-fixtures-v1\n":
            raise ValueError("Refusing to write into a non-empty directory not marked as synthetic fixtures")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / ".kshemos-synthetic-fixtures").write_text("synthetic-fixtures-v1\n", encoding="utf-8")
    (destination / "manifest.json").write_text(json.dumps(bundle["manifest"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (destination / "dataset.json").write_text(json.dumps(bundle["data"], indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (destination / "application-payloads.json").write_text(json.dumps(bundle["application_payloads"], indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_dataset(path: Path) -> dict:
    _require_synthetic_environment()
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Dataset root must be an object")
    blocked = set(filter(None, os.getenv("KSHEMOS_SYNTHETIC_BLOCKLIST", "").splitlines()))
    validate_dataset(payload, blocked)
    validate_relationships(payload)
    expected_payloads = _validate_application_contracts(payload)
    payload_path = path.parent / "application-payloads.json"
    manifest_path = path.parent / "manifest.json"
    if not payload_path.is_file() or not manifest_path.is_file():
        raise ValueError("Generated fixture bundle is missing its application payloads or manifest")
    stored_payloads = json.loads(payload_path.read_text(encoding="utf-8"))
    if stored_payloads != expected_payloads:
        raise ValueError("Application payload export does not match validated fixture records")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("generator_version") != GENERATOR_VERSION or manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Fixture manifest version does not match this generator/schema")
    if manifest.get("synthetic_only") is not True:
        raise ValueError("Fixture manifest is not marked synthetic-only")
    expected_counts = {key: len(value) for key, value in payload.items()}
    if manifest.get("record_counts") != expected_counts:
        raise ValueError("Fixture manifest record counts do not match the dataset")
    if manifest.get("application_payload_counts") != {key: len(value) for key, value in expected_payloads.items()}:
        raise ValueError("Fixture manifest application payload counts do not match the export")
    manifest_config = FixtureConfig.model_validate(manifest.get("configuration", {}))
    if manifest.get("seed") != manifest_config.seed or len(payload.get("citizens", [])) != manifest_config.size:
        raise ValueError("Fixture manifest seed/size does not match the dataset configuration")
    return payload
