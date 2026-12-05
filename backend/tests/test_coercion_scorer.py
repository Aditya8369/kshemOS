"""Unit tests for multilingual coercion transcript scorer."""

from app.services.transcript_analyzer import analyze_transcript


def test_multilingual_digital_arrest_coercion_detected():
    res = analyze_transcript(
        [
            "Hello, I am calling from CBI narcotics department.",
            "You are under digital arrest, फोन मत काटना और किसी को मत बताना।",
            "Transfer immediately to verify your account.",
        ]
    )
    assert res["verdict"] == "critical"
    assert res["coercion_score"] >= 60
    assert "impersonation" in res["matched_categories"]
    assert "digital_arrest_isolation" in res["matched_categories"]


def test_benign_transcript_low_risk():
    res = analyze_transcript(["Hi, your parcel has arrived at the reception desk."])
    assert res["verdict"] == "low_risk"
    assert res["coercion_score"] == 0
