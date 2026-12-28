"""SIM-swap, impossible-travel cell-tower, and VoIP CLI anomaly detector."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TowerEvent:
    timestamp: str
    cell_id: str
    lat: float
    lon: float
    imsi_suffix: str
    carrier: str


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def analyze_telecom_events(
    phone_number: str,
    events: list[TowerEvent],
    is_voip_cli: bool = False,
) -> dict:
    """Correlate SIM-swap, impossible-travel tower hops, and VoIP CLI signals."""
    anomalies: list[dict] = []
    score = 0

    if is_voip_cli or phone_number.startswith(("+44", "+1", "+855", "+95")):
        anomalies.append(
            {
                "type": "voip_or_foreign_cli",
                "severity": "high",
                "detail": f"Suspicious CLI route detected for {phone_number}",
            }
        )
        score += 35

    for prev, curr in zip(events, events[1:]):
        if prev.imsi_suffix != curr.imsi_suffix or prev.carrier != curr.carrier:
            anomalies.append(
                {
                    "type": "sim_swap_imsi_change",
                    "severity": "critical",
                    "detail": f"IMSI/carrier changed from {prev.carrier}({prev.imsi_suffix}) to {curr.carrier}({curr.imsi_suffix})",
                    "timestamp": curr.timestamp,
                }
            )
            score += 45

        t1 = datetime.fromisoformat(prev.timestamp.replace("Z", "+00:00"))
        t2 = datetime.fromisoformat(curr.timestamp.replace("Z", "+00:00"))
        hours = max((t2 - t1).total_seconds() / 3600.0, 1e-4)
        dist_km = haversine_km(prev.lat, prev.lon, curr.lat, curr.lon)
        speed_kmh = dist_km / hours

        if dist_km > 50 and speed_kmh > 900:
            anomalies.append(
                {
                    "type": "impossible_travel_tower_hop",
                    "severity": "high",
                    "detail": f"Moved {dist_km:.1f} km in {hours:.2f}h ({speed_kmh:.0f} km/h)",
                    "timestamp": curr.timestamp,
                }
            )
            score += 35

    score = min(score, 100)
    verdict = "critical" if score >= 70 else "suspicious" if score >= 35 else "normal"
    return {
        "phone_number": phone_number,
        "risk_score": score,
        "verdict": verdict,
        "anomaly_count": len(anomalies),
        "anomalies": anomalies,
    }


def correlate_sim_and_forwarding(
    phone_number: str,
    sim_swap_timestamp: str | None = None,
    forwarding_code: str = "",
    hours_since_swap: float | None = None,
) -> dict:
    """
    Correlate recent SIM-swap timestamps with silent call-forwarding USSD codes
    (*21* / *401* / **21*) and return a 0-100 takeover risk score plus immediate
    carrier-lock / deactivation USSD codes.
    """
    import re

    code_clean = (forwarding_code or "").strip()
    has_unconditional_forward = bool(re.search(r"(\*21\*|\*\*21\*|\*401\*|\*402\*)", code_clean))
    recent_swap = (hours_since_swap is not None and hours_since_swap <= 48.0) or bool(sim_swap_timestamp)

    score = 0
    signals: list[dict] = []
    if recent_swap:
        score += 50
        signals.append({
            "type": "recent_sim_swap",
            "severity": "critical",
            "timestamp": sim_swap_timestamp or "Within 48h",
            "detail": "Recent IMSI / SIM-swap event detected on subscriber line.",
        })
    if has_unconditional_forward:
        score += 45
        signals.append({
            "type": "silent_call_forwarding",
            "severity": "critical",
            "timestamp": "Active",
            "detail": f"Silent call-forwarding USSD pattern detected: {code_clean}",
        })
    if recent_swap and has_unconditional_forward:
        score = min(100, score + 5)

    verdict = "CRITICAL_TAKEOVER_RISK" if score >= 70 else "ELEVATED_RISK" if score >= 35 else "NORMAL"
    return {
        "phone_number": phone_number,
        "takeover_risk_score": score,
        "verdict": verdict,
        "signals": signals,
        "carrier_lock_ussd_codes": [
            {"action": "Disable All Call Forwarding", "ussd": "##002#"},
            {"action": "Cancel Unconditional Forwarding (*21*)", "ussd": "##21#"},
            {"action": "Jio/Airtel SIM Lock & Aadhaar Biometric Lock", "ussd": "*99*99*1#"},
        ],
    }
