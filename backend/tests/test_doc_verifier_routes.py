"""
HTTP route coverage for /api/documents/* warrant verification (issue #384).

The doc_verifier router + warrant_forensics service existed complete but
were never registered, so both the multipart upload and JSON text
verification endpoints 404'd.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


FAKE_NOTICE_TEXT = (
    "IN THE COURT OF THE SPECIAL JUDGE\n"
    "WARRANT OF ARREST\n"
    "This warrant is issued under Section 73 CrPC directing arrest of the "
    "accused. Sent via WhatsApp by an unknown number demanding payment "
    "through a personal UPI ID within two hours or face immediate arrest."
)


def test_verify_text_route(client):
    """POST /api/documents/verify-text returns a structured forensics report."""
    response = client.post(
        "/api/documents/verify-text",
        json={"filename": "warrant_notice.txt", "text": FAKE_NOTICE_TEXT},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "warrant_notice.txt"


def test_verify_upload_route(client):
    """POST /api/documents/verify accepts a multipart file upload."""
    response = client.post(
        "/api/documents/verify",
        files={"file": ("warrant_notice.txt", FAKE_NOTICE_TEXT.encode(), "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["filename"] == "warrant_notice.txt"
