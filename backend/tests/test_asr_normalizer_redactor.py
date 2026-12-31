"""Unit tests for multilingual ASR normalization & PII redaction (#1108)."""

from __future__ import annotations

from app.services.asr_normalizer_redactor import normalize_and_redact_segments


def test_normalizes_hinglish_flags_low_confidence_and_redacts_pii():
    res = normalize_and_redact_segments(
        [
            {
                "text": "Turant paise bhejo OTP is 482910 phone 9876543210 acct 501004928172",
                "language": "hi-en",
                "confidence": 0.45,
            },
            {
                "text": "Hello sir",
                "language": "en",
                "confidence": 0.92,
            },
        ],
        confidence_threshold=0.65,
    )
    assert res["segment_count"] == 2
    assert res["low_confidence_count"] == 1
    assert res["total_redactions"] == 3
    seg0 = res["segments"][0]
    assert seg0["low_confidence"] is True
    assert "482910" not in seg0["redacted_text"]
    assert "9876543210" not in seg0["redacted_text"]
    assert "501004928172" not in seg0["redacted_text"]
    assert "immediately" in seg0["normalized_text"]
    assert "money" in seg0["normalized_text"]
