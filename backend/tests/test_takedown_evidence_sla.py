import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.takedown_evidence_sla import (  # noqa: E402
    build_takedown_evidence_package,
    evaluate_takedown_sla,
)


def test_evidence_package_is_deterministic_and_sla_escalates_overdue():
    sub_time = datetime(2026, 12, 28, 0, 0, tzinfo=timezone.utc)
    pkg1 = build_takedown_evidence_package(
        request_id="TD-100",
        domain="fake-bank.example",
        phishing_urls=["https://fake-bank.example/login", "https://fake-bank.example/otp"],
        whois_snapshot={"registrar": "ExampleRegistrar"},
        dns_records=[{"type": "A", "value": "203.0.113.10"}],
        abuse_contacts=["abuse@registrar.example"],
        evidence_refs=["EV-1"],
        sla_hours=24.0,
        submitted_at=sub_time,
    )
    pkg2 = build_takedown_evidence_package(
        request_id="TD-100",
        domain="fake-bank.example",
        phishing_urls=["https://fake-bank.example/otp", "https://fake-bank.example/login"],
        whois_snapshot={"registrar": "ExampleRegistrar"},
        dns_records=[{"type": "A", "value": "203.0.113.10"}],
        abuse_contacts=["abuse@registrar.example"],
        evidence_refs=["EV-1"],
        sla_hours=24.0,
        submitted_at=sub_time,
    )

    assert pkg1["package_sha256"] == pkg2["package_sha256"]
    assert pkg1["status"] == "submitted"
    assert pkg1["takedown_confirmed"] is False

    now = sub_time + timedelta(hours=30)
    resolved_pkg = {**pkg1, "request_id": "TD-101", "status": "resolved"}
    fresh_pkg = build_takedown_evidence_package(
        request_id="TD-102",
        domain="fresh.example",
        phishing_urls=["https://fresh.example/"],
        sla_hours=24.0,
        submitted_at=now - timedelta(hours=4),
    )

    report = evaluate_takedown_sla(
        [pkg1, resolved_pkg, fresh_pkg],
        reference_time=now,
    )
    by_id = {r["request_id"]: r for r in report["requests"]}

    assert by_id["TD-100"]["status"] == "escalated"
    assert by_id["TD-100"]["is_overdue"] is True
    assert by_id["TD-101"]["status"] == "resolved"
    assert by_id["TD-102"]["status"] == "submitted"
    assert report["escalated_count"] == 1


def test_evidence_package_validates_required_fields():
    with pytest.raises(ValueError, match="phishing_url"):
        build_takedown_evidence_package(
            request_id="TD-BAD",
            domain="bad.example",
            phishing_urls=[],
        )
