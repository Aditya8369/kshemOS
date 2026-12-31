"""Unit and API tests for UPI deep-link & QR sandbox validator (#1107)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import upi_inspector
from app.services.upi_sandbox_validator import validate_upi_sandbox


def test_sandbox_validates_pay_collect_duplicates_and_malformed():
    ok = validate_upi_sandbox("upi://pay?pa=shop@okaxis&pn=LocalShop&am=150&cu=INR&tn=Groceries")
    assert ok["valid"] is True
    assert ok["intent_type"] == "pay"
    assert ok["risk_band"] == "low"

    collect = validate_upi_sandbox("upi://collect?pa=refund.help@ybl&pn=Cashback&am=5000&cu=INR")
    assert collect["valid"] is True
    assert collect["intent_type"] == "collect"
    assert collect["risk_band"] == "critical"

    dup = validate_upi_sandbox("upi://pay?pa=a@upi&pa=b@upi&am=10")
    assert dup["valid"] is False

    bad_scheme = validate_upi_sandbox("javascript:alert(1)")
    assert bad_scheme["valid"] is False


def test_upi_sandbox_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(upi_inspector.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/upi/sandbox-validate",
        json={"payload": "upi://collect?pa=prize@upi&am=1000&cu=INR"},
    )
    assert resp.status_code == 200
    assert resp.json()["intent_type"] == "collect"
