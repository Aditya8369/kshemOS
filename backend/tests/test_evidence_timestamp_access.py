from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.routers import evidence
from app.security import Principal, get_current_principal


def test_timestamp_actions_require_case_scope_and_binding_role():
    client = TestClient(app)
    verify = "/api/evidence/EVD-TEST/verify-tsa"
    bind = "/api/evidence/EVD-TEST/bind-tsa"
    assert client.post(verify).status_code == 401
    assert client.post(bind).status_code == 401

    principal = Principal("supervisor", subject="supervisor", jurisdictions=frozenset({"Pune"}),
                          case_ids=frozenset({"INC-OTHER"}))
    with (
        patch.dict(app.dependency_overrides, {get_current_principal: lambda: principal}),
        patch.object(evidence, "_lookup_incident", return_value={"id": "INC-TEST", "region": "Pune"}),
        patch.object(evidence.evidence_service, "get_evidence", return_value={"incident_id": "INC-TEST"}),
        patch.object(evidence.evidence_service, "verify_tsa_certificate_chain", return_value={}) as verify_tsa,
        patch.object(evidence.evidence_service, "bind_pending_tsa_timestamp", return_value={}) as bind_tsa,
    ):
        assert client.post(verify).status_code == 404
        assert client.post(bind).status_code == 404
        verify_tsa.assert_not_called()
        bind_tsa.assert_not_called()

        principal = Principal("responder", subject="responder", jurisdictions=frozenset({"Pune"}),
                              case_ids=frozenset({"INC-TEST"}))
        assert client.post(verify).status_code == 200
        assert client.post(bind).status_code == 403
        bind_tsa.assert_not_called()

        principal = Principal("supervisor", subject="supervisor", jurisdictions=frozenset({"Pune"}),
                              case_ids=frozenset({"INC-TEST"}))
        assert client.post(bind).status_code == 200
        bind_tsa.assert_called_once_with("EVD-TEST")
