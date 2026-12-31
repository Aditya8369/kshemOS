import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.routers.rule_dry_run import router  # noqa: E402
from app.services.sandboxed_rule_ast import (  # noqa: E402
    UnsafeRuleError,
    diff_rule_expressions,
    evaluate_sandboxed_rule,
)


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_sandboxed_evaluator_matches_safe_boolean_and_regex_expressions():
    expr = "contains('digital arrest') and regex_match(r'\\b(cbi|ed)\\b') and not contains('training')"
    assert evaluate_sandboxed_rule(expr, "Caller claims CBI digital arrest warrant") is True
    assert evaluate_sandboxed_rule(expr, "CBI digital arrest awareness training") is False
    assert evaluate_sandboxed_rule(expr, "Friendly coffee invite") is False


@pytest.mark.parametrize(
    "unsafe_expr",
    [
        "__import__('os').system('id')",
        "eval('1+1')",
        "open('/etc/passwd')",
        "regex_match(r'(a+)+$')",
        "contains(x)",
        "1 + 2",
    ],
)
def test_unsafe_and_redos_expressions_rejected_with_422(unsafe_expr: str):
    with pytest.raises(UnsafeRuleError):
        evaluate_sandboxed_rule(unsafe_expr, "sample")

    client = _client()
    resp = client.post(
        "/api/rules/dry-run/ast-diff",
        json={
            "active_expression": "contains('upi')",
            "candidate_expression": unsafe_expr,
            "corpus": [{"incident_id": "INC-1", "text": "sample"}],
        },
    )
    assert resp.status_code == 422


def test_dry_run_diff_reports_accurate_classification_deltas():
    client = _client()
    resp = client.post(
        "/api/rules/dry-run/ast-diff",
        json={
            "active_expression": "contains('otp')",
            "candidate_expression": "contains('otp') or contains('kyc')",
            "corpus": [
                {"incident_id": "INC-1", "text": "Share your OTP now"},
                {"incident_id": "INC-2", "text": "Update KYC link immediately"},
                {"incident_id": "INC-3", "text": "Weather forecast"},
            ],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["newly_matched"] == ["INC-2"]
    assert data["newly_missed"] == []
    assert data["unchanged_matched"] == ["INC-1"]
    assert data["unchanged_unmatched"] == ["INC-3"]
    assert data["production_modified"] is False
