"""Comprehensive tests for the Interactive Scam-Baiting Honeypot & Citizen Roleplay Simulator."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import fraud_graph, honeypot_engine

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_honeypot_state():
    honeypot_engine.reset()
    yield
    honeypot_engine.reset()


class TestScenarioCatalogAndSessionLifecycle:
    def test_lists_at_least_four_core_scam_playbooks(self):
        res = client.get("/api/honeypot/scenarios")
        assert res.status_code == 200
        scenarios = res.json()["scenarios"]
        ids = {s["scenario_id"] for s in scenarios}
        assert {
            "digital_arrest",
            "bank_kyc",
            "courier_parcel",
            "prepaid_task",
        }.issubset(ids)
        for s in scenarios:
            assert s["pressure_stages"] == ["Low", "Urgency", "Legal Threat", "Isolation Demand"]

    def test_start_session_initializes_low_pressure_and_tactic_xray(self):
        res = client.post("/api/honeypot/session", json={"scenario_id": "digital_arrest"})
        assert res.status_code == 201
        data = res.json()
        assert data["session_id"].startswith("HB-")
        assert data["scenario_id"] == "digital_arrest"
        assert data["status"] == "active"
        assert data["pressure_level"] == "Low"
        assert data["resilience_score"] == 70
        assert len(data["messages"]) == 1
        opening = data["messages"][0]
        assert opening["speaker"] == "scammer"
        assert len(opening["tactics"]) >= 1
        assert any(t["tactic"] == "False Authority" for t in opening["tactics"])
        # Opening Digital Arrest prompt includes caller phone IOC
        assert any(ioc["ioc_type"] == "phone_number" for ioc in data["extracted_iocs"])

    def test_start_session_rejects_unknown_scenario(self):
        res = client.post("/api/honeypot/session", json={"scenario_id": "nonexistent_scam"})
        assert res.status_code == 422


class TestEscalationStateMachineAndMistakeDetection:
    def test_pressure_escalates_across_all_four_stages(self):
        start = client.post("/api/honeypot/session", json={"scenario_id": "digital_arrest"}).json()
        sid = start["session_id"]
        assert start["pressure_level"] == "Low"

        turn1 = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "Wait, why is my Aadhaar linked to a parcel?"},
        )
        assert turn1.status_code == 200
        d1 = turn1.json()
        assert d1["pressure_level"] == "Urgency"
        assert d1["messages"][-1]["speaker"] == "scammer"
        assert any(
            t["tactic"] == "Manufactured Urgency" for t in d1["messages"][-1]["tactics"]
        )

        turn2 = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "Okay, my OTP is 492184, please check."},
        ).json()
        assert turn2["pressure_level"] == "Legal Threat"
        assert any(m["mistake_type"] == "shared_otp" for m in turn2["mistakes"])
        assert turn2["resilience_score"] < 70

        turn3 = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "Please don't arrest me, I am locking the room and joining the video call."},
        ).json()
        assert turn3["pressure_level"] == "Isolation Demand"
        assert any(m["mistake_type"] == "accepted_isolation" for m in turn3["mistakes"])

    @pytest.mark.parametrize(
        ("reply_text", "expected_mistake"),
        [
            ("Here is the OTP: 883910", "shared_otp"),
            ("I am installing AnyDesk now and sharing my screen code", "agreed_screen_share"),
            ("Sending the Rs 45,000 UPI transfer right now", "initiated_upi_transfer"),
            ("My Aadhaar number is 1234-5678-9012", "shared_identity_pii"),
            ("I am locking the room and won't tell anyone", "accepted_isolation"),
        ],
    )
    def test_detects_all_high_risk_citizen_mistakes(self, reply_text, expected_mistake):
        sid = client.post(
            "/api/honeypot/session", json={"scenario_id": "bank_kyc"}
        ).json()["session_id"]

        res = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": reply_text},
        )
        assert res.status_code == 200
        body = res.json()
        assert any(m["mistake_type"] == expected_mistake for m in body["mistakes"])
        assert body["last_turn_evaluation"]["resilience_delta"] < 0
        assert body["resilience_score"] < 70

    def test_rewards_safe_deflections_without_false_positive_mistakes(self):
        sid = client.post(
            "/api/honeypot/session", json={"scenario_id": "courier_parcel"}
        ).json()["session_id"]

        res = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={
                "message": (
                    "I refuse to share any OTP or pay money. Give me an official FIR number "
                    "on a gov.in email—I am hanging up and calling 1930."
                )
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["mistakes"] == []
        deflection_types = {d["deflection_type"] for d in body["safe_deflections"]}
        assert "broke_isolation_1930" in deflection_types
        assert "demanded_official_verification" in deflection_types
        assert "refused_payment_or_otp" in deflection_types
        assert body["resilience_score"] > 70

    def test_reply_validation_and_completed_session_guard(self):
        assert (
            client.post("/api/honeypot/session/HB-MISSING/reply", json={"message": "hi"}).status_code
            == 404
        )
        sid = client.post(
            "/api/honeypot/session", json={"scenario_id": "prepaid_task"}
        ).json()["session_id"]

        assert (
            client.post(f"/api/honeypot/session/{sid}/reply", json={"message": "   "}).status_code
            == 422
        )

        done = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "I am hanging up and reporting to 1930.", "end_session": True},
        )
        assert done.status_code == 200
        assert done.json()["status"] == "completed"

        after = client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "One more message"},
        )
        assert after.status_code == 422


class TestIocExtractionFraudGraphBridgeAndDebrief:
    def test_debrief_returns_resilience_mistakes_and_fraud_graph_payload(self):
        sid = client.post(
            "/api/honeypot/session", json={"scenario_id": "digital_arrest"}
        ).json()["session_id"]

        # Turn 1 -> Urgency (surfaces phishing URL)
        client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "What is this case about?"},
        )
        # Turn 2 -> Legal Threat (surfaces UPI VPA) + high-risk mistake
        client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "Okay, my Aadhaar is 9988-7766-5544, tell me how to clear this."},
        )
        # Turn 3 -> Isolation Demand (surfaces AnyDesk link & second phone) + mistake
        client.post(
            f"/api/honeypot/session/{sid}/reply",
            json={"message": "I am sending the UPI transfer now.", "end_session": True},
        )

        debrief_res = client.get(f"/api/honeypot/session/{sid}/debrief")
        assert debrief_res.status_code == 200
        debrief = debrief_res.json()

        assert debrief["session_id"] == sid
        assert debrief["pressure_peak"] == "Isolation Demand"
        assert debrief["resilience_score"] < 55
        assert debrief["resilience_grade"] in {"At Risk", "Compromised"}
        assert len(debrief["mistakes"]) >= 2
        assert len(debrief["turning_points"]) == 3

        ioc_types = {ioc["ioc_type"] for ioc in debrief["extracted_iocs"]}
        assert {"upi_vpa", "phishing_url", "phone_number"}.issubset(ioc_types)

        upi_ioc = next(i for i in debrief["extracted_iocs"] if i["ioc_type"] == "upi_vpa")
        assert upi_ioc["value"] == "cbi.escrow.clearance@okaxis"

        # Verify Fraud Graph (NetworkX) was actually populated
        fg = debrief["fraud_graph_payload"]
        assert fg["nodes_added"] >= 1 or len(fg["nodes"]) >= 3
        assert fg["ring_id"] is not None
        graph = fraud_graph.get_graph_snapshot()
        assert fg["hub_node"] in graph
        upi_node = f"UPI-{upi_ioc['value']}"
        assert upi_node in graph
        ring_info = fraud_graph.get_ring_info(upi_node)
        assert ring_info["harvested_by_honeypot"] is True
        assert ring_info["mule_probability"] >= 0.96

        # Verify Officer Copilot intelligence feed has the session entry
        feed = client.get("/api/honeypot/intel-feed").json()["items"]
        assert any(item["session_id"] == sid for item in feed)

    def test_pasted_transcript_ioc_extraction_whitelists_gov_urls_and_ignores_emails(self):
        res = client.post(
            "/api/honeypot/extract-iocs",
            json={
                "transcript": (
                    "URGENT SBI KYC blocked! Pay Rs 1999 to sbi.kyc.verify@ybl or open "
                    "https://sbi-kyc-update.top/login and call +91-9811002233. "
                    "Do not contact support@example.com or https://cybercrime.gov.in."
                ),
                "scenario_id": "bank_kyc",
            },
        )
        assert res.status_code == 200
        data = res.json()
        iocs = data["extracted_iocs"]
        values = {i["value"] for i in iocs}

        assert "sbi.kyc.verify@ybl" in values
        assert "https://sbi-kyc-update.top/login" in values
        assert "+91-9811002233" in values
        # Official safety URL and generic email should NOT be flagged as scammer IOCs
        assert "https://cybercrime.gov.in" not in values
        assert "support@example.com" not in values
        assert any(t["tactic"] == "Manufactured Urgency" for t in data["tactics"])
        assert data["fraud_graph_payload"]["ring_id"] is not None

    def test_debrief_missing_session_returns_404(self):
        assert client.get("/api/honeypot/session/HB-DOES-NOT-EXIST/debrief").status_code == 404
