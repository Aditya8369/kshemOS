"""Unit and API tests for storefront domain-age & trust scorer (#1113)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers import storefront_audit
from app.services.storefront_trust_scorer import score_storefront_trust


def test_new_domain_with_extreme_discounts_flagged_high_risk():
    res = score_storefront_trust(
        domain="mega-deals-99.xyz",
        domain_age_days=10,
        has_return_policy=False,
        has_legal_address=False,
        discount_ratio=0.85,
        upi_prepaid_only=True,
    )
    assert res["risk_band"] == "critical"
    assert res["risk_score"] >= 75
    codes = {d["code"] for d in res["deductions"]}
    assert "NEW_DOMAIN_UNDER_30D" in codes
    assert "EXTREME_DISCOUNT_RATIO" in codes


def test_unknown_domain_age_distinguished_from_young_domain():
    res = score_storefront_trust(domain="newbrand.in", domain_age_days=None)
    assert res["risk_score"] == 0
    assert res["unknown_signals"] == ["domain_age_days"]

    new_legit = score_storefront_trust(domain="freshshop.in", domain_age_days=15)
    assert new_legit["risk_band"] == "medium"  # Age alone is not high/critical


def test_storefront_trust_api_endpoint():
    test_app = FastAPI()
    test_app.include_router(storefront_audit.router)
    client = TestClient(test_app)

    resp = client.post(
        "/api/storefront/trust-score",
        json={"domain": "flashsale.top", "domain_age_days": 5, "discount_ratio": 0.9},
    )
    assert resp.status_code == 200
    assert resp.json()["risk_band"] in {"high", "critical"}
