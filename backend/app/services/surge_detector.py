from datetime import datetime, timedelta, timezone

REGION_COORDS = {
    "Pune": {"state": "Maharashtra", "lat": 18.5204, "lng": 73.8567, "officers_on_duty": 6},
    "Mumbai": {"state": "Maharashtra", "lat": 19.0760, "lng": 72.8777, "officers_on_duty": 9},
    "Bengaluru": {"state": "Karnataka", "lat": 12.9716, "lng": 77.5946, "officers_on_duty": 7},
    "Delhi NCR": {"state": "Delhi", "lat": 28.6139, "lng": 77.2090, "officers_on_duty": 8},
    "Hyderabad": {"state": "Telangana", "lat": 17.3850, "lng": 78.4867, "officers_on_duty": 5},
    "Jaipur": {"state": "Rajasthan", "lat": 26.9124, "lng": 75.7873, "officers_on_duty": 3},
}

TYPOLOGIES = [
    "digital_arrest",
    "customs_parcel",
    "upi_collect_lure",
    "kyc_sim_block",
    "investment_task",
]

_SEED_EVENTS = [
    {"region": "Pune", "typology": "digital_arrest", "hours_ago": 0.4, "loss_inr": 245000},
    {"region": "Pune", "typology": "digital_arrest", "hours_ago": 0.9, "loss_inr": 180000},
    {"region": "Pune", "typology": "digital_arrest", "hours_ago": 1.3, "loss_inr": 310000},
    {"region": "Pune", "typology": "customs_parcel", "hours_ago": 1.7, "loss_inr": 95000},
    {"region": "Pune", "typology": "digital_arrest", "hours_ago": 2.2, "loss_inr": 150000},
    {"region": "Pune", "typology": "upi_collect_lure", "hours_ago": 8.5, "loss_inr": 24000},
    {"region": "Pune", "typology": "digital_arrest", "hours_ago": 14.0, "loss_inr": 120000},
    {"region": "Mumbai", "typology": "upi_collect_lure", "hours_ago": 0.6, "loss_inr": 65000},
    {"region": "Mumbai", "typology": "digital_arrest", "hours_ago": 1.4, "loss_inr": 520000},
    {"region": "Mumbai", "typology": "investment_task", "hours_ago": 2.8, "loss_inr": 190000},
    {"region": "Mumbai", "typology": "kyc_sim_block", "hours_ago": 7.0, "loss_inr": 42000},
    {"region": "Mumbai", "typology": "digital_arrest", "hours_ago": 11.5, "loss_inr": 280000},
    {"region": "Mumbai", "typology": "customs_parcel", "hours_ago": 18.0, "loss_inr": 110000},
    {"region": "Bengaluru", "typology": "customs_parcel", "hours_ago": 0.3, "loss_inr": 340000},
    {"region": "Bengaluru", "typology": "customs_parcel", "hours_ago": 0.8, "loss_inr": 215000},
    {"region": "Bengaluru", "typology": "customs_parcel", "hours_ago": 1.5, "loss_inr": 410000},
    {"region": "Bengaluru", "typology": "digital_arrest", "hours_ago": 2.1, "loss_inr": 275000},
    {"region": "Bengaluru", "typology": "investment_task", "hours_ago": 3.2, "loss_inr": 160000},
    {"region": "Bengaluru", "typology": "customs_parcel", "hours_ago": 12.0, "loss_inr": 130000},
    {"region": "Delhi NCR", "typology": "kyc_sim_block", "hours_ago": 1.1, "loss_inr": 88000},
    {"region": "Delhi NCR", "typology": "digital_arrest", "hours_ago": 2.6, "loss_inr": 390000},
    {"region": "Delhi NCR", "typology": "upi_collect_lure", "hours_ago": 5.4, "loss_inr": 31000},
    {"region": "Delhi NCR", "typology": "investment_task", "hours_ago": 9.8, "loss_inr": 220000},
    {"region": "Hyderabad", "typology": "investment_task", "hours_ago": 0.7, "loss_inr": 145000},
    {"region": "Hyderabad", "typology": "digital_arrest", "hours_ago": 3.5, "loss_inr": 205000},
    {"region": "Hyderabad", "typology": "upi_collect_lure", "hours_ago": 15.0, "loss_inr": 19500},
    {"region": "Jaipur", "typology": "upi_collect_lure", "hours_ago": 0.5, "loss_inr": 48000},
    {"region": "Jaipur", "typology": "upi_collect_lure", "hours_ago": 1.2, "loss_inr": 62000},
    {"region": "Jaipur", "typology": "kyc_sim_block", "hours_ago": 2.0, "loss_inr": 39000},
    {"region": "Jaipur", "typology": "upi_collect_lure", "hours_ago": 16.5, "loss_inr": 25000},
]

_LIVE_EVENTS: list[dict] = []


def ingest_telemetry_event(
    region: str,
    typology: str,
    loss_inr: float = 0.0,
) -> dict:
    clean_region = (region or "Pune").strip()
    if clean_region not in REGION_COORDS:
        REGION_COORDS[clean_region] = {
            "state": "India",
            "lat": 20.5937,
            "lng": 78.9629,
            "officers_on_duty": 4,
        }

    clean_typology = (typology or "digital_arrest").strip().lower().replace(" ", "_")
    if clean_typology not in TYPOLOGIES:
        clean_typology = "digital_arrest"

    event = {
        "region": clean_region,
        "typology": clean_typology,
        "hours_ago": 0.05,
        "loss_inr": max(0.0, float(loss_inr)),
    }
    _LIVE_EVENTS.append(event)
    return event


def compute_regional_heatmap(window_hours: int = 6) -> dict:
    bounded_window = max(1, min(48, int(window_hours)))
    all_events = [*_SEED_EVENTS, *_LIVE_EVENTS]
    now = datetime.now(timezone.utc)

    region_buckets: dict[str, dict] = {}
    for region_name, meta in REGION_COORDS.items():
        region_buckets[region_name] = {
            "region": region_name,
            "state": meta["state"],
            "lat": meta["lat"],
            "lng": meta["lng"],
            "officers_on_duty": meta["officers_on_duty"],
            "active_count": 0,
            "baseline_count": 0,
            "total_loss_inr": 0.0,
            "typology_counts": {t: 0 for t in TYPOLOGIES},
        }

    for ev in all_events:
        reg = ev["region"]
        if reg not in region_buckets:
            continue
        age = float(ev["hours_ago"])
        typ = ev["typology"]
        if age <= bounded_window:
            region_buckets[reg]["active_count"] += 1
            region_buckets[reg]["total_loss_inr"] += float(ev["loss_inr"])
            if typ in region_buckets[reg]["typology_counts"]:
                region_buckets[reg]["typology_counts"][typ] += 1
        elif age <= bounded_window * 4:
            region_buckets[reg]["baseline_count"] += 1

    clusters = []
    surge_alerts = []

    for reg, data in region_buckets.items():
        active = data["active_count"]
        baseline_avg = max(0.5, data["baseline_count"] / 3.0)
        velocity_per_hr = round(active / bounded_window, 2)
        surge_ratio = round(active / baseline_avg, 2)
        load_per_officer = round(active / max(1, data["officers_on_duty"]), 2)

        dominant_typology = max(
            data["typology_counts"].items(), key=lambda kv: kv[1]
        )[0]

        intensity = min(
            100,
            int(active * 14 + max(0.0, (surge_ratio - 1.0) * 18) + load_per_officer * 15),
        )

        if surge_ratio >= 2.2 or intensity >= 75:
            alert_level = "critical_surge"
        elif surge_ratio >= 1.5 or intensity >= 48:
            alert_level = "elevated_spike"
        else:
            alert_level = "normal"

        cluster_item = {
            "region": reg,
            "state": data["state"],
            "lat": data["lat"],
            "lng": data["lng"],
            "officers_on_duty": data["officers_on_duty"],
            "active_incidents": active,
            "velocity_per_hour": velocity_per_hr,
            "surge_multiplier": surge_ratio,
            "load_per_officer": load_per_officer,
            "total_loss_inr": round(data["total_loss_inr"], 2),
            "dominant_typology": dominant_typology,
            "typology_breakdown": data["typology_counts"],
            "heat_intensity": intensity,
            "alert_level": alert_level,
        }
        clusters.append(cluster_item)

        if alert_level != "normal":
            surge_alerts.append(
                {
                    "alert_id": f"SRG-{reg[:3].upper()}-{bounded_window}H",
                    "region": reg,
                    "severity": "critical" if alert_level == "critical_surge" else "high",
                    "dominant_typology": dominant_typology,
                    "surge_multiplier": surge_ratio,
                    "velocity_per_hour": velocity_per_hr,
                    "recommended_action": (
                        f"Deploy +{max(1, round(load_per_officer))} rapid-response officers in {reg} "
                        f"for {dominant_typology.replace('_', ' ')} triage."
                    ),
                }
            )

    clusters.sort(key=lambda c: c["heat_intensity"], reverse=True)
    surge_alerts.sort(key=lambda a: a["surge_multiplier"], reverse=True)

    return {
        "generated_at": now.isoformat(),
        "window_hours": bounded_window,
        "total_active_incidents": sum(c["active_incidents"] for c in clusters),
        "total_window_loss_inr": round(
            sum(c["total_loss_inr"] for c in clusters), 2
        ),
        "surge_alert_count": len(surge_alerts),
        "surge_alerts": surge_alerts,
        "clusters": clusters,
    }


REGION_PINCODES = {
    "Pune": ["411001", "411004", "411038", "411057"],
    "Mumbai": ["400001", "400051", "400076", "400093"],
    "Bengaluru": ["560001", "560034", "560066", "560103"],
    "Delhi NCR": ["110001", "110019", "110075", "110092"],
    "Hyderabad": ["500001", "500032", "500081", "500084"],
    "Jaipur": ["302001", "302015", "302019", "302021"],
}


def detect_regional_surges(window_hours: int = 2) -> dict:
    """
    Rolling-window z-score / EWMA anomaly detector grouped by region and
    scam_category, returning active surge zones and affected pincodes.
    """
    import math

    all_events = [*_SEED_EVENTS, *_LIVE_EVENTS]
    grouped: dict[tuple[str, str], list[dict]] = {}
    for ev in all_events:
        key = (ev["region"], ev["typology"])
        grouped.setdefault(key, []).append(ev)

    surge_zones = []
    for (region, scam_category), evs in grouped.items():
        recent = [e for e in evs if e["hours_ago"] <= window_hours]
        baseline = [e for e in evs if e["hours_ago"] > window_hours]
        recent_count = len(recent)
        baseline_rate = max(0.5, len(baseline) / 22.0) * window_hours
        # EWMA + z-score approximation
        ewma = round(0.7 * recent_count + 0.3 * baseline_rate, 2)
        std = max(0.5, math.sqrt(baseline_rate))
        z_score = round((recent_count - baseline_rate) / std, 2)

        if z_score >= 1.5 or recent_count >= 3:
            surge_zones.append({
                "region": region,
                "scam_category": scam_category,
                "recent_incidents": recent_count,
                "ewma_score": ewma,
                "z_score": z_score,
                "affected_pincodes": REGION_PINCODES.get(region, ["110001"]),
                "severity": "CRITICAL" if z_score >= 3.0 else "HIGH",
            })

    surge_zones.sort(key=lambda s: s["z_score"], reverse=True)
    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "window_hours": window_hours,
        "active_surge_count": len(surge_zones),
        "surge_zones": surge_zones,
    }