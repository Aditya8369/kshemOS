"""Multilingual (English + Hindi/Hinglish) scam keyword & coercion scorer."""

from __future__ import annotations

import re
import unicodedata

COERCION_CUES: dict[str, tuple[int, tuple[str, ...]]] = {
    "impersonation": (
        30,
        (
            "cbi",
            "enforcement directorate",
            "ed officer",
            "customs",
            "narcotics",
            "police station",
            "cyber cell",
            "rbi",
            "गिरफ्तारी",
            "सीबीआई",
            "कस्टम्स",
        ),
    ),
    "digital_arrest_isolation": (
        30,
        (
            "digital arrest",
            "stay on video",
            "do not disconnect",
            "nobody should know",
            "lock the door",
            "डिजिटल अरेस्ट",
            "फोन मत काटना",
            "किसी को मत बताना",
        ),
    ),
    "urgency_and_payment": (
        25,
        (
            "transfer immediately",
            "verify your account",
            "security deposit",
            "warrant issued",
            "freeze your account",
            "तुरंत ट्रांसफर",
            "खाता सीज",
            "वारंट",
        ),
    ),
}

_NEGATION_OR_ADVISORY_RE = re.compile(
    r"\b(?:not|never|fake|scam\s+warning|avoid|don'?t\s+believe|no\s+such|awareness|alert|beware|myth)\b",
    re.IGNORECASE,
)

# Keywords that contain imperative negation as part of the coercion cue itself.
_SELF_NEGATED_CUES = frozenset({"do not disconnect", "don't tell anyone", "nobody should know", "फोन मत काटना", "किसी को मत बताना"})

_TRANSLITERATION_REPLACEMENTS: tuple[tuple[str, str], ...] = (
    ("turant transfer", "transfer immediately"),
    ("khata freeze", "freeze your account"),
    ("khata seize", "freeze your account"),
    ("phone mat katna", "do not disconnect"),
    ("kisi ko mat batana", "nobody should know"),
    ("c b i", "cbi"),
    ("r b i", "rbi"),
    ("u p i", "upi"),
)


def _normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text or "").lower()
    normalized = re.sub(r"[\u200b-\u200f\ufeff]", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    for src, dst in _TRANSLITERATION_REPLACEMENTS:
        normalized = normalized.replace(src, dst)
    return normalized


def _is_ascii_keyword(keyword: str) -> bool:
    return all(ord(ch) < 128 for ch in keyword)


def _find_keyword_span(normalized_text: str, keyword: str) -> tuple[int, int] | None:
    kw_norm = _normalize_text(keyword)
    if not kw_norm:
        return None
    if _is_ascii_keyword(kw_norm):
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(kw_norm)}(?![a-z0-9])", re.IGNORECASE)
        match = pattern.search(normalized_text)
        return match.span() if match else None
    # For Devanagari / non-ASCII tokens, ensure surrounding whitespace or string boundary
    pattern = re.compile(rf"(?<!\S){re.escape(kw_norm)}(?!\S)")
    match = pattern.search(normalized_text)
    if match:
        return match.span()
    pos = normalized_text.find(kw_norm)
    return (pos, pos + len(kw_norm)) if pos != -1 else None


def _is_negated_or_advisory(normalized_text: str, start: int, end: int, keyword: str) -> bool:
    if keyword.lower() in _SELF_NEGATED_CUES:
        return False
    window_start = max(0, start - 32)
    window_end = min(len(normalized_text), end + 24)
    context_before = normalized_text[window_start:start]
    context_after = normalized_text[end:window_end]
    return bool(
        _NEGATION_OR_ADVISORY_RE.search(context_before)
        or re.search(r"\b(?:is\s+fake|is\s+a\s+scam|scam\s+alert)\b", context_after, re.IGNORECASE)
    )


def analyze_transcript(segments: list[str]) -> dict:
    """Score transcript segments for multilingual coercion, isolation, and impersonation cues."""
    analyzed_segments: list[dict] = []
    matched_categories: set[str] = set()
    all_suppressed: list[dict] = []
    total_score = 0

    for idx, text in enumerate(segments):
        normalized = _normalize_text(text)
        seg_cues: list[str] = []
        suppressed_cues: list[dict] = []
        seg_score = 0

        for category, (weight, keywords) in COERCION_CUES.items():
            matched_active = False
            for kw in keywords:
                span = _find_keyword_span(normalized, kw)
                if not span:
                    continue
                if _is_negated_or_advisory(normalized, span[0], span[1], kw):
                    suppressed_cues.append(
                        {
                            "category": category,
                            "keyword": kw,
                            "start": span[0],
                            "end": span[1],
                            "reason": "negated_or_advisory_context",
                        }
                    )
                    continue
                matched_active = True
                break

            if matched_active:
                seg_cues.append(category)
                matched_categories.add(category)
                seg_score += weight

        total_score = min(100, total_score + seg_score)
        all_suppressed.extend(suppressed_cues)
        analyzed_segments.append(
            {
                "index": idx,
                "text": text,
                "cues": seg_cues,
                "suppressed_cues": suppressed_cues,
                "segment_score": min(100, seg_score),
            }
        )

    verdict = (
        "critical"
        if total_score >= 60
        else "suspicious"
        if total_score >= 25
        else "low_risk"
    )
    return {
        "coercion_score": total_score,
        "verdict": verdict,
        "matched_categories": sorted(matched_categories),
        "suppressed_cues": all_suppressed,
        "segments": analyzed_segments,
    }


TACTIC_PATTERNS: dict[str, tuple[int, str, tuple[str, ...]]] = {
    "ISOLATION": (
        35,
        "critical",
        ("do not disconnect", "stay on video", "lock the door", "nobody should know", "don't tell anyone", "keep camera on"),
    ),
    "AUTHORITY_THREAT": (
        35,
        "critical",
        ("cbi", "enforcement directorate", "digital arrest", "non-bailable", "warrant", "police station", "supreme court"),
    ),
    "FINANCIAL_URGENCY": (
        30,
        "high",
        ("transfer immediately", "security deposit", "rbi safe account", "freeze your account", "within 30 minutes", "upi"),
    ),
}


def analyze_coercion_tactics(segments: list[str]) -> dict:
    """
    Score each utterance for ISOLATION, AUTHORITY_THREAT, and FINANCIAL_URGENCY
    coercion tactics, returning span offsets, per-line tactic tags, and overall
    coercion index (0-100).
    """
    lines: list[dict] = []
    total_index = 0

    for idx, text in enumerate(segments):
        normalized = _normalize_text(text)
        tactics: list[str] = []
        spans: list[dict] = []
        suppressed_spans: list[dict] = []
        line_score = 0
        max_severity = "low"

        for tactic, (weight, sev, keywords) in TACTIC_PATTERNS.items():
            for kw in keywords:
                span = _find_keyword_span(normalized, kw)
                if not span:
                    continue
                if _is_negated_or_advisory(normalized, span[0], span[1], kw):
                    suppressed_spans.append({
                        "tactic": tactic,
                        "keyword": kw,
                        "start": span[0],
                        "end": span[1],
                        "reason": "negated_or_advisory_context",
                    })
                    continue
                if tactic not in tactics:
                    tactics.append(tactic)
                    line_score += weight
                if sev == "critical":
                    max_severity = "critical"
                elif sev == "high" and max_severity != "critical":
                    max_severity = "high"
                spans.append({"tactic": tactic, "keyword": kw, "start": span[0], "end": span[1]})

        total_index = min(100, total_index + line_score)
        lines.append({
            "index": idx,
            "text": text,
            "tactics": tactics,
            "severity": max_severity if tactics else "none",
            "line_score": min(100, line_score),
            "spans": spans,
            "suppressed_spans": suppressed_spans,
        })

    return {
        "coercion_index": total_index,
        "verdict": "CRITICAL_COERCION" if total_index >= 60 else "ELEVATED_PRESSURE" if total_index >= 25 else "LOW_RISK",
        "lines": lines,
    }
