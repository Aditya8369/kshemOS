"""
Contract test for the SMS verifier prefix (issue #341).

The frontend's verifySmsHeaderApi / unshortenUrlApi must call paths the
backend actually registers. Before the fix they posted to
/api/sms/verify-header and /api/url/unshorten (both 404) while the live
router sits at /api/sms-verifier/{verify,unshorten}.
"""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

API_JS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "api.js"


def _frontend_path(fn_name: str) -> str:
    source = API_JS.read_text(encoding="utf-8")
    match = re.search(rf"function {fn_name}.*?fetch\(`[^`]*?(/api/[^`]+?)`", source, re.S)
    assert match, f"{fn_name} must fetch a /api path"
    return match.group(1)


@pytest.fixture
def client():
    return TestClient(app)


def test_frontend_sms_paths_are_registered(client):
    """Every path the frontend SMS functions call must exist in OpenAPI."""
    registered = set(app.openapi()["paths"].keys())
    for fn in ("verifySmsHeaderApi", "unshortenUrlApi"):
        path = _frontend_path(fn)
        assert path in registered, f"{fn} calls unregistered path {path}"


def test_sms_verify_endpoint_responds(client):
    """POST the frontend's verify path with the view's payload shape."""
    path = _frontend_path("verifySmsHeaderApi")
    response = client.post(
        path,
        json={"header": "AD-SBIINB", "message_body": "Your OTP is 123456"},
    )
    assert response.status_code == 200
