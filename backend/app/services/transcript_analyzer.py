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
