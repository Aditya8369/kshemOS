from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
        default_factory=lambda: {"new": 0.3, "under_review": 0.3, "in_progress": 0.25, "resolved": 0.15}
    )
    scenarios: list[Literal["duplicate_reports", "delayed_notifications", "suspicious_transactions", "incomplete_evidence"]] = Field(
        default_factory=lambda: ["duplicate_reports", "delayed_notifications", "suspicious_transactions", "incomplete_evidence"]
    )

    @staticmethod
    def _check_distribution(value: dict[str, float], allowed: set[str]) -> dict[str, float]:
        if not value or set(value) - allowed or any(v < 0 for v in value.values()):
            raise ValueError("Distribution contains unsupported keys or negative weights")
        if abs(sum(value.values()) - 1.0) > 1e-6:
            raise ValueError("Distribution weights must sum to 1.0")
        return value

    @model_validator(mode="after")
    def validate_distributions(self):
        self._check_distribution(self.severity_distribution, {"low", "medium", "high", "critical"})
        self._check_distribution(self.workflow_distribution, {"new", "under_review", "in_progress", "resolved"})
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
    category: Literal["scam_call", "fraud_transaction", "identity_phishing", "other"]
    description: str
    region: str
    severity: str
    status: str
    opened_at: datetime
    report_ids: list[str]


class SyntheticTransaction(BaseModel):
    id: str
    incident_id: str
    account_reference: str
    amount_minor: int = Field(ge=100, le=500000)
    currency: Literal["INR"] = "INR"
    occurred_at: datetime
    sequence: int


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


FIRST_NAMES = ("Aarav", "Mira", "Ishaan", "Tara", "Kabir", "Anaya", "Dev", "Ira")
LAST_NAMES = ("Example", "Sample", "Fiction", "Demo", "Test", "Mock")
CATEGORIES = ("scam_call", "fraud_transaction", "identity_phishing", "other")


def validate_relationships(dataset: dict) -> None:
    citizens = {item["id"] for item in dataset["citizens"]}
    incidents = {item["id"] for item in dataset["incidents"]}
    if len(citizens) != len(dataset["citizens"]) or len(incidents) != len(dataset["incidents"]):
        raise ValueError("Duplicate citizen or incident identifiers")
    for incident in dataset["incidents"]:
        if incident["citizen_id"] not in citizens:
            raise ValueError("Incident references an unknown citizen")
    for incident in dataset["incidents"]:
        expected_reports = {item["id"] for item in dataset["reports"] if item["incident_id"] == incident["id"]}
        if set(incident["report_ids"]) != expected_reports:
            raise ValueError("Incident report references are inconsistent")
    for item in dataset["reports"]:
        if item["incident_id"] not in incidents or item["citizen_id"] not in citizens:
            raise ValueError("Report contains an unknown incident or citizen reference")
    for collection in ("transactions", "evidence", "analyst_actions"):
        for item in dataset[collection]:
            if item["incident_id"] not in incidents:
                raise ValueError(f"{collection} contains an unknown incident reference")


def generate_dataset(config: FixtureConfig | dict) -> dict:
    cfg = config if isinstance(config, FixtureConfig) else FixtureConfig.model_validate(config)
    rng = random.Random(cfg.seed)
    base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    citizens, incidents, transactions, reports, evidence, actions = [], [], [], [], [], []
    for index in range(cfg.size):
        suffix = f"{index + 1:05d}"
        citizen_id, incident_id = f"SYN-CIT-{suffix}", f"SYN-INC-{suffix}"
        created = base_time + timedelta(minutes=index * 17)
        citizen = SyntheticCitizen(
            id=citizen_id,
            name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}-{suffix}",
            email=f"citizen-{suffix}@example.invalid",
            phone=f"+1-202-555-{100 + index:04d}",
            address=f"{100 + index} Example Lane, Test District, {cfg.region}",
            language=cfg.language,
        )
        report_ids = [f"SYN-RPT-{suffix}-1"]
        if "duplicate_reports" in cfg.scenarios and index % 5 == 0:
            report_ids.append(f"SYN-RPT-{suffix}-2")
        severity = rng.choices(list(cfg.severity_distribution), weights=list(cfg.severity_distribution.values()))[0]
        status = rng.choices(list(cfg.workflow_distribution), weights=list(cfg.workflow_distribution.values()))[0]
        incident = SyntheticIncident(
            id=incident_id, citizen_id=citizen_id, category=rng.choice(CATEGORIES),
            description=f"Synthetic training scenario {suffix}; not a real complaint or threat report.",
            region=cfg.region, severity=severity, status=status, opened_at=created, report_ids=report_ids,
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
        evidence.append(SyntheticEvidence(
            id=f"SYN-EVD-{suffix}", incident_id=incident_id,
            media_type=rng.choice(["image", "document", "audio"]),
            checksum=hashlib.sha256(f"fixture:{cfg.seed}:{suffix}".encode()).hexdigest(),
            captured_at=created + timedelta(minutes=5),
            metadata_complete=not ("incomplete_evidence" in cfg.scenarios and index % 6 == 0),
        ).model_dump(mode="json"))
        action_names = ["opened", "reviewed"]
        if status in {"in_progress", "resolved"}:
            action_names.append("escalated")
        if status == "resolved":
            action_names.append("resolved")
        for action_index, action_name in enumerate(action_names):
            action_time = created + timedelta(minutes=action_index * (90 if "delayed_notifications" in cfg.scenarios and index % 3 == 0 else 10))
            actions.append(SyntheticAnalystAction(
                id=f"SYN-ACT-{suffix}-{action_index + 1}", incident_id=incident_id,
                action=action_name, actor_reference=f"SYN-ANALYST-{(index % 4) + 1:02d}",
                occurred_at=action_time,
            ).model_dump(mode="json"))
    dataset = {
        "citizens": citizens, "incidents": incidents, "transactions": transactions,
        "reports": reports, "evidence": evidence, "analyst_actions": actions,
    }
    for collection, schema in (("citizens", SyntheticCitizen), ("incidents", SyntheticIncident),
                               ("transactions", SyntheticTransaction), ("reports", SyntheticReport),
                               ("evidence", SyntheticEvidence), ("analyst_actions", SyntheticAnalystAction)):
        dataset[collection] = [schema.model_validate(item).model_dump(mode="json") for item in dataset[collection]]
    validate_relationships(dataset)
    validate_dataset(dataset)
    manifest = {
        "generator_version": GENERATOR_VERSION, "seed": cfg.seed,
        "schema_version": SCHEMA_VERSION, "configuration": cfg.model_dump(),
        "record_counts": {key: len(value) for key, value in dataset.items()},
        "synthetic_only": True,
        "warning": "Synthetic data only. Not evidence, a real complaint, or a verified threat report.",
    }
    return {"manifest": manifest, "data": dataset}


def write_dataset(bundle: dict, destination: Path) -> None:
    destination = destination.resolve()
    if destination.exists() and any(destination.iterdir()) and not (destination / ".kshemos-synthetic-fixtures").is_file():
        raise ValueError("Refusing to write into a non-empty directory not marked as synthetic fixtures")
    destination.mkdir(parents=True, exist_ok=True)
    marker = destination / ".kshemos-synthetic-fixtures"
    marker.write_text("synthetic-fixtures-v1\\n", encoding="utf-8")
    (destination / "manifest.json").write_text(json.dumps(bundle["manifest"], indent=2, sort_keys=True) + "\\n", encoding="utf-8")
    (destination / "dataset.json").write_text(json.dumps(bundle["data"], indent=2, sort_keys=True) + "\\n", encoding="utf-8")


def load_dataset(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Dataset root must be an object")
    blocked = set(filter(None, __import__("os").getenv("KSHEMOS_SYNTHETIC_BLOCKLIST", "").splitlines()))
    validate_dataset(payload, blocked)
    validate_relationships(payload)
    return payload
