"""Confidence-weighted multilingual ASR transcript normalization and PII redaction."""

from __future__ import annotations

import re
from typing import Any

_OTP_RE = re.compile(r"\b(otp(?:\s+is|\s*:)?\s*)(\d{4,8})\b", re.I)
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?|0)?\b[6-9]\d{9}\b")
_ACCOUNT_RE = re.compile(r"\b\d{11,18}\b")

_HINGLISH_CANONICAL: dict[str, str] = {
    "paise": "money",
    "paisa": "money",
    "turant": "immediately",
    "giraftari": "arrest",
    "band": "blocked",
    "khatam": "closed",
    "bhejo": "transfer",
    "bhejiye": "transfer",
    "mat batana": "do not tell",
    "udane": "immediately",
    "share pannunga": "share",
}


def normalize_and_redact_segments(
    segments: list[dict[str, Any]],
    *,
    confidence_threshold: float = 0.65,
) -> dict[str, Any]:
    """Normalize transliterated keywords, flag low-confidence segments, and redact PII."""
    if not (0.0 <= confidence_threshold <= 1.0):
        raise ValueError("confidence_threshold must be between 0.0 and 1.0")

    processed: list[dict[str, Any]] = []
    low_confidence_count = 0
    redaction_count = 0
    weighted_sum = 0.0
    weight_total = 0.0

    for idx, seg in enumerate(segments or []):
        raw_text = str(seg.get("text") or "").strip()
        lang = str(seg.get("language") or "en").strip().lower()
        raw_conf = seg.get("confidence")
        conf = float(raw_conf) if raw_conf is not None else 0.0
        conf = max(0.0, min(1.0, conf))
        is_low_conf = raw_conf is None or conf < confidence_threshold
        if is_low_conf:
            low_confidence_count += 1

        redacted = raw_text
        redacted, n_otp = _OTP_RE.subn(r"\1[OTP_REDACTED]", redacted)
        redacted, n_acct = _ACCOUNT_RE.subn("[ACCOUNT_REDACTED]", redacted)
        redacted, n_phone = _PHONE_RE.subn("[PHONE_REDACTED]", redacted)
        seg_redactions = n_otp + n_acct + n_phone
        redaction_count += seg_redactions

        normalized = redacted.lower()
        applied_mappings: list[str] = []
        for src, dst in _HINGLISH_CANONICAL.items():
            if src in normalized:
                normalized = normalized.replace(src, dst)
                applied_mappings.append(f"{src}->{dst}")

        tok_len = max(1, len(raw_text.split()))
        weighted_sum += conf * tok_len
        weight_total += tok_len

        processed.append(
            {
                "segment_index": idx,
                "language": lang,
                "confidence": round(conf, 4),
                "low_confidence": is_low_conf,
                "redacted_text": redacted,
                "normalized_text": normalized,
                "applied_mappings": applied_mappings,
                "redactions_applied": seg_redactions,
            }
        )

    avg_conf = round(weighted_sum / weight_total, 4) if weight_total > 0 else 0.0
    return {
        "segment_count": len(processed),
        "weighted_confidence": avg_conf,
        "low_confidence_count": low_confidence_count,
        "total_redactions": redaction_count,
        "confidence_threshold": confidence_threshold,
        "segments": processed,
        "uncertainty_note": "Low-confidence ASR segments are flagged and should not be treated as verified fact.",
    }
