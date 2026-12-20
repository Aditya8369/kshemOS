import io
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.main import app

client = TestClient(app)


def _create_synthetic_note_png(sharp: bool = True) -> bytes:
    width, height = (1200, 560) if sharp else (120, 60)
    image = Image.new("RGB", (width, height), color=(232, 241, 236))
    draw = ImageDraw.Draw(image)

    if sharp:
        for step in range(20, width - 20, 24):
            draw.line([(step, 20), (step, height - 20)], fill=(45, 95, 80), width=2)
        for y_pos in range(30, height - 30, 28):
            draw.rectangle(
                [40, y_pos, width - 40, y_pos + 8],
                outline=(28, 72, 60),
                width=2,
            )
        draw.ellipse([480, 140, 720, 420], outline=(18, 52, 44), width=4)

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def test_root_health_check():
    response = client.get("/")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, dict)
    assert any(key in payload for key in ("status", "service", "name", "message"))


def test_digital_arrest_scam_analyze_high_vs_low_risk():
    scam_payload = {
        "transcript": (
            "This is CBI Mumbai Cyber Crime. Your FedEx parcel to Taiwan was seized "
            "with illegal passports. You are under digital arrest. Stay on Skype video "
            "and transfer Rs 150000 via RTGS to clear your name immediately."
        ),
        "caller_claims_to_be": "CBI Inspector",
        "caller_number": "+919820441190",
    }
    high_res = client.post("/api/scam/analyze", json=scam_payload)
    assert high_res.status_code == 200
    high_data = high_res.json()
    assert high_data["risk_score"] >= 60
    assert high_data["risk_band"] in {"high", "critical"}
    assert isinstance(high_data.get("matched_patterns", []), list)
    assert high_data.get("recommendation")

    benign_payload = {
        "transcript": "Hello, calling from the dental clinic to confirm your 4 PM appointment.",
    }
    low_res = client.post("/api/scam/analyze", json=benign_payload)
    assert low_res.status_code == 200
    low_data = low_res.json()
    assert low_data["risk_score"] < high_data["risk_score"]


def test_counterfeit_currency_scan_accepts_synthetic_png():
    note_bytes = _create_synthetic_note_png(sharp=True)
    response = client.post(
        "/api/currency/scan",
        files={"image": ("note_500.png", note_bytes, "image/png")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["verdict"] in {"likely_genuine", "suspicious", "inconclusive"}
    assert 0.0 <= float(data["confidence"]) <= 1.0
    assert isinstance(data.get("reasons"), list)
    assert isinstance(data.get("signals"), dict)


def test_fraud_graph_ring_lookup_mule_account(monkeypatch):
    analyst_token = "graph-analyst-test-token-with-sufficient-length-123"
    monkeypatch.setenv(
        "FRAUD_GRAPH_ANALYST_TOKENS",
        f'{{"{analyst_token}": "ANALYST-001"}}',
    )
    response = client.get(
        "/api/graph/ring/ACC-1002",
        headers={"Authorization": f"Bearer {analyst_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["account_id"] == "ACC-1002"
    assert isinstance(data["is_flagged"], bool)
    assert 0.0 <= float(data["mule_probability"]) <= 1.0
    assert float(data["mule_probability"]) >= 0.5
    assert isinstance(data.get("connected_accounts"), list)


def test_citizen_assistant_ask_report_and_officer_copilot_flow():
    ask_res = client.post(
        "/api/citizen/ask",
        json={
            "question": "Someone claiming to be from customs says my parcel is seized and demands money.",
            "language": "en",
        },
    )
    assert ask_res.status_code == 200
    ask_data = ask_res.json()
    assert isinstance(ask_data.get("answer"), str)
    assert len(ask_data["answer"].strip()) > 0

    report_res = client.post(
        "/api/citizen/report",
        json={
            "reporter_name": "Ananya Joshi",
            "language": "en",
            "category": "Digital Arrest",
            "description": "Caller impersonated CBI officer and demanded RTGS transfer to ACC-1002.",
            "region": "Pune",
        },
    )
    assert report_res.status_code == 200
    report_data = report_res.json()
    report_id = report_data["report_id"]
    assert report_id.startswith("RPT-")
    assert report_data.get("draft_fir")

    copilot_res = client.get(
        f"/api/officer/case/{report_id}",
        params={"account_id": "ACC-1002"},
    )
    assert copilot_res.status_code == 200
    case_data = copilot_res.json()
    assert case_data["case_id"] == report_id
    assert case_data["priority"] in {"low", "medium", "high", "critical"}
    assert isinstance(case_data.get("summary"), str)
    assert len(case_data["summary"].strip()) > 0
    assert isinstance(case_data.get("suggested_next_steps"), list)