"""Multilingual (English + Hindi/Hinglish) scam keyword & coercion scorer."""

from __future__ import annotations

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


def analyze_transcript(segments: list[str]) -> dict:
    """Score transcript segments for multilingual coercion, isolation, and impersonation cues."""
    analyzed_segments: list[dict] = []
    matched_categories: set[str] = set()
    total_score = 0

    for idx, text in enumerate(segments):
        lowered = text.lower()
        seg_cues: list[str] = []
        seg_score = 0

        for category, (weight, keywords) in COERCION_CUES.items():
            if any(kw in lowered for kw in keywords):
                seg_cues.append(category)
                matched_categories.add(category)
                seg_score += weight

        total_score = min(100, total_score + seg_score)
        analyzed_segments.append(
            {
                "index": idx,
                "text": text,
                "cues": seg_cues,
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
        lower = text.lower()
        tactics: list[str] = []
        spans: list[dict] = []
        line_score = 0
        max_severity = "low"

        for tactic, (weight, sev, keywords) in TACTIC_PATTERNS.items():
            for kw in keywords:
                pos = lower.find(kw)
                if pos != -1:
                    if tactic not in tactics:
                        tactics.append(tactic)
                        line_score += weight
                    if sev == "critical":
                        max_severity = "critical"
                    elif sev == "high" and max_severity != "critical":
                        max_severity = "high"
                    spans.append({"tactic": tactic, "keyword": kw, "start": pos, "end": pos + len(kw)})

        total_index = min(100, total_index + line_score)
        lines.append({
            "index": idx,
            "text": text,
            "tactics": tactics,
            "severity": max_severity if tactics else "none",
            "line_score": min(100, line_score),
            "spans": spans,
        })

    return {
        "coercion_index": total_index,
        "verdict": "CRITICAL_COERCION" if total_index >= 60 else "ELEVATED_PRESSURE" if total_index >= 25 else "LOW_RISK",
        "lines": lines,
    }
