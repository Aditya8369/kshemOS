"""Focused unit tests for transcript_analyzer token-boundary and negation handling."""

from app.services.transcript_analyzer import analyze_coercion_tactics, analyze_transcript


def test_token_boundary_avoids_substring_false_positives():
    result = analyze_transcript(["The satellite orbit is stable and we forbid tampering."])
    assert result["coercion_score"] == 0
    assert result["verdict"] == "low_risk"
    assert result["matched_categories"] == []


def test_negated_and_advisory_statements_are_suppressed():
    result = analyze_transcript(["Awareness alert: this is not a digital arrest call."])
    assert result["coercion_score"] == 0
    assert len(result["suppressed_cues"]) >= 1
    assert result["suppressed_cues"][0]["category"] == "digital_arrest_isolation"


def test_active_multilingual_and_hinglish_coercion_is_detected():
    result = analyze_transcript(
        [
            "Main C B I officer bol raha hoon, phone mat katna.",
            "Turant transfer warna डिजिटल अरेस्ट hoga.",
        ]
    )
    assert result["coercion_score"] >= 60
    assert result["verdict"] == "critical"
    assert "impersonation" in result["matched_categories"]
    assert "digital_arrest_isolation" in result["matched_categories"]


def test_analyze_coercion_tactics_records_suppressed_spans():
    res = analyze_coercion_tactics(["Never share your UPI PIN with strangers."])
    assert res["coercion_index"] == 0
    assert len(res["lines"][0]["suppressed_spans"]) >= 1
