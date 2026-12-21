"""
HTTP route coverage for the /api/money-trail/* endpoints (issue #244).

The frontend's 10 money-trail API functions call these routes; before this
fix no router was registered for the prefix, so every call returned 404.
"""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import Principal, get_current_principal


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'trail.db'}")
    officer = Principal(role="officer", case_ids=frozenset({"CASE-2026-DELHI-01", "CASE-HTTP-INGEST-01"}))
    monkeypatch.setitem(app.dependency_overrides, get_current_principal, lambda: officer)
    return TestClient(app)


def test_analysis_route(client):
    """GET /api/money-trail/analysis returns the reconstructed trail."""
    response = client.get(
        "/api/money-trail/analysis", params={"case_id": "CASE-2026-DELHI-01"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-2026-DELHI-01"
    assert data["total_volume_inr"] == 4550000.0
    assert len(data["nodes"]) > 0
    assert len(data["edges"]) > 0


def test_ingest_route(client):
    """POST /api/money-trail/ingest parses a raw CSV into a reconstruction."""
    csv_input = (
        "utr_number,timestamp_iso,sender_account,sender_bank,sender_ifsc,"
        "receiver_account,receiver_bank,receiver_ifsc,amount,txn_type\n"
        "TXN001,2026-11-10T08:00:00Z,VICTIM_A,SBI,SBIN001,MULE_LAYER1,HDFC,HDFC001,500000,IMPS\n"
        "TXN002,2026-11-10T08:15:00Z,MULE_LAYER1,HDFC,HDFC001,MULE_EXIT,ICICI,ICIC001,500000,RTGS\n"
    )
    response = client.post(
        "/api/money-trail/ingest",
        json={"case_id": "CASE-HTTP-INGEST-01", "raw_csv": csv_input, "format": "CSV"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-HTTP-INGEST-01"
    assert data["total_volume_inr"] == 500000.0
    assert data["total_victims"] == 1
    assert len(data["edges"]) == 2


def test_section_102_schedule_route(client):
    """GET /api/money-trail/section-102-schedule returns the freeze schedule."""
    response = client.get(
        "/api/money-trail/section-102-schedule",
        params={"case_id": "CASE-2026-DELHI-01"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-2026-DELHI-01"
    assert data["accounts_count"] > 0
    assert "Section 102 Code of Criminal Procedure" in data["statutory_declaration"]


def test_sample_csv_route(client):
    """GET /api/money-trail/sample-csv returns ingestible sample data."""
    response = client.get("/api/money-trail/sample-csv")
    assert response.status_code == 200
    data = response.json()
    assert data["format"] == "CSV"
    assert "UTR202611100001" in data["csv_data"]
    assert data["csv_data"].splitlines()[0].startswith("utr_number,")


def test_cluster_analysis_route(client):
    """GET /api/money-trail/cluster-analysis returns Louvain community metrics."""
    response = client.get(
        "/api/money-trail/cluster-analysis", params={"case_id": "CASE-2026-DELHI-01"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-2026-DELHI-01"
    assert data["total_nodes"] > 0
    assert data["total_edges"] > 0
    assert data["louvain_communities_count"] >= 1
    assert 0 < data["modularity_score"] <= 1
    assert len(data["communities"]) >= 1
    assert isinstance(data["archetype_detections"], list)


def test_pmla_str_route(client):
    """GET /api/money-trail/pmla-str returns an FIU-IND ready STR dossier."""
    response = client.get(
        "/api/money-trail/pmla-str", params={"case_id": "CASE-2026-DELHI-01"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-2026-DELHI-01"
    assert data["report_reference_no"].startswith("STR-FIU-IND-")
    assert len(data["hash_sha256"]) == 64


def test_pmla_str_export_route(client):
    """POST /api/money-trail/pmla-str/export honours export options."""
    response = client.post(
        "/api/money-trail/pmla-str/export",
        json={
            "case_id": "CASE-2026-DELHI-01",
            "target_account_ids": ["ACC-HUB-MULE-CENTRAL"],
            "export_format": "JSON",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["case_id"] == "CASE-2026-DELHI-01"
    assert data["report_reference_no"].startswith("STR-FIU-IND-")


def test_legacy_trail_routes_still_registered(client):
    """The pre-existing /api/trail routes used by MoneyTrailExplorer keep working."""
    accounts = client.get("/api/trail/accounts")
    assert accounts.status_code == 200
    listing = accounts.json()["accounts"]
    assert len(listing) > 0

    source = listing[0]["account_id"]
    trace = client.get(f"/api/trail/trace/{source}")
    assert trace.status_code == 200
