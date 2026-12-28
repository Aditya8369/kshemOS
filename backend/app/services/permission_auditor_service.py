"""Android Permission Abuse & Spyware Risk Auditor service."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

MAX_REPORT_BYTES = 2 * 1024 * 1024  # 2 MB

PERMISSION_CATALOG: dict[str, dict[str, Any]] = {
    "android.permission.READ_SMS": {
        "name": "Read SMS",
        "category": "sms_messaging",
        "sensitivity": "high",
        "weight": 14,
        "description": "Allows reading incoming SMS messages including OTPs and banking alerts.",
        "abuse_scenario": "Intercepting one-time passwords (OTPs) or financial transaction alerts.",
        "recommendation": "Revoke SMS access unless the app is your default messaging app.",
    },
    "android.permission.RECEIVE_SMS": {
        "name": "Receive SMS",
        "category": "sms_messaging",
        "sensitivity": "high",
        "weight": 14,
        "description": "Allows monitoring incoming SMS messages in real time.",
        "abuse_scenario": "Real-time OTP interception and silent forwarding.",
        "recommendation": "Disable SMS permission for non-messaging applications.",
    },
    "android.permission.READ_CONTACTS": {
        "name": "Read Contacts",
        "category": "contacts_call_logs",
        "sensitivity": "medium",
        "weight": 8,
        "description": "Allows reading the user's saved contacts.",
        "abuse_scenario": "Harvesting contacts for extortion, harassment, or spam.",
        "recommendation": "Review whether the app genuinely needs contact access.",
    },
    "android.permission.READ_CALL_LOG": {
        "name": "Read Call Log",
        "category": "contacts_call_logs",
        "sensitivity": "high",
        "weight": 12,
        "description": "Allows reading incoming and outgoing call history.",
        "abuse_scenario": "Profiling personal and professional communication patterns.",
        "recommendation": "Restrict call log access to your default dialer.",
    },
    "android.permission.RECORD_AUDIO": {
        "name": "Record Audio (Microphone)",
        "category": "camera_mic",
        "sensitivity": "high",
        "weight": 14,
        "description": "Allows recording audio via the device microphone.",
        "abuse_scenario": "Unauthorized ambient or call audio recording.",
        "recommendation": "Set microphone access to 'Ask every time' or revoke it.",
    },
    "android.permission.CAMERA": {
        "name": "Camera",
        "category": "camera_mic",
        "sensitivity": "high",
        "weight": 12,
        "description": "Allows capturing photos and video.",
        "abuse_scenario": "Covert image or video capture.",
        "recommendation": "Restrict camera access to 'While using the app' only.",
    },
    "android.permission.ACCESS_FINE_LOCATION": {
        "name": "Precise Location",
        "category": "location",
        "sensitivity": "medium",
        "weight": 8,
        "description": "Allows accessing precise GPS location.",
        "abuse_scenario": "Tracking physical movements and home/work locations.",
        "recommendation": "Use approximate location when precise location is unnecessary.",
    },
    "android.permission.ACCESS_BACKGROUND_LOCATION": {
        "name": "Background Location",
        "category": "location",
        "sensitivity": "high",
        "weight": 14,
        "description": "Allows accessing device location even when the app is closed.",
        "abuse_scenario": "Continuous covert location tracking.",
        "recommendation": "Change location access from 'Allow all the time' to 'While using'.",
    },
    "android.permission.READ_EXTERNAL_STORAGE": {
        "name": "Read External Storage",
        "category": "storage_files",
        "sensitivity": "medium",
        "weight": 6,
        "description": "Allows reading files and media from shared storage.",
        "abuse_scenario": "Exfiltrating personal photos or documents.",
        "recommendation": "Limit storage access using Android's scoped media picker.",
    },
    "android.permission.MANAGE_EXTERNAL_STORAGE": {
        "name": "All Files Access",
        "category": "storage_files",
        "sensitivity": "high",
        "weight": 14,
        "description": "Grants broad read/write access to all files on the device.",
        "abuse_scenario": "Bulk access to sensitive documents and backups.",
        "recommendation": "Revoke All Files Access unless required by a trusted file manager.",
    },
    "android.permission.BIND_ACCESSIBILITY_SERVICE": {
        "name": "Accessibility Service",
        "category": "accessibility",
        "sensitivity": "critical",
        "weight": 22,
        "description": "Can read screen content and simulate taps/gestures across other apps.",
        "abuse_scenario": "Reading OTPs, banking screens, or granting itself extra permissions.",
        "recommendation": "Disable Accessibility access immediately if not required for disability assistance.",
    },
    "android.permission.BIND_NOTIFICATION_LISTENER_SERVICE": {
        "name": "Notification Access",
        "category": "notification_access",
        "sensitivity": "critical",
        "weight": 18,
        "description": "Can read all incoming notifications including OTPs and private messages.",
        "abuse_scenario": "Harvesting OTPs and private chats from notification banners.",
        "recommendation": "Revoke Notification Access for untrusted applications.",
    },
    "android.permission.BIND_DEVICE_ADMIN": {
        "name": "Device Administrator",
        "category": "device_admin",
        "sensitivity": "critical",
        "weight": 20,
        "description": "Grants elevated device-control privileges and hinders uninstallation.",
        "abuse_scenario": "Preventing removal or locking the user out of the device.",
        "recommendation": "Deactivate Device Admin privileges in Settings before uninstalling.",
    },
    "android.permission.INTERNET": {
        "name": "Internet Access",
        "category": "network_internet",
        "sensitivity": "low",
        "weight": 2,
        "description": "Allows opening network sockets and transmitting data.",
        "abuse_scenario": "Used in combination with sensitive permissions to exfiltrate data.",
        "recommendation": "Normal on its own; review alongside granted sensitive permissions.",
    },
    "android.permission.RECEIVE_BOOT_COMPLETED": {
        "name": "Run at Startup",
        "category": "background_execution",
        "sensitivity": "low",
        "weight": 4,
        "description": "Allows the app to start automatically after device reboot.",
        "abuse_scenario": "Maintaining persistent background monitoring after restart.",
        "recommendation": "Review startup behavior for unfamiliar apps.",
    },
    "android.permission.FOREGROUND_SERVICE": {
        "name": "Foreground Service (Background Execution)",
        "category": "background_execution",
        "sensitivity": "low",
        "weight": 4,
        "description": "Allows running persistent background operations.",
        "abuse_scenario": "Keeping recording or tracking processes active continuously.",
        "recommendation": "Check active background battery usage and revoke unneeded access.",
    },
}

COMBINATION_RULES: list[dict[str, Any]] = [
    {
        "id": "accessibility_plus_notification",
        "title": "Accessibility Service + Notification Access",
        "severity": "critical",
        "score_bonus": 25,
        "required_categories": ["accessibility", "notification_access"],
        "explanation": "Combining screen-reading Accessibility privileges with Notification Access enables broad monitoring and unauthorized interaction across apps.",
        "abuse_scenario": "Interception of OTPs, banking credentials, and automated UI taps.",
        "recommendation": "Disable both Accessibility and Notification Access for untrusted apps immediately.",
    },
    {
        "id": "sms_contacts_internet",
        "title": "SMS + Contacts + Internet",
        "severity": "high",
        "score_bonus": 20,
        "required_categories": ["sms_messaging", "contacts_call_logs", "network_internet"],
        "explanation": "The app can read SMS/contacts and transmit collected data over the internet.",
        "abuse_scenario": "Exfiltration of contact lists and SMS OTPs to remote servers.",
        "recommendation": "Revoke SMS and Contacts permissions unless strictly required.",
    },
    {
        "id": "mic_camera_background",
        "title": "Microphone + Camera + Background Execution",
        "severity": "high",
        "score_bonus": 20,
        "required_categories": ["camera_mic", "background_execution"],
        "explanation": "Audio/video capture permissions combined with background execution create covert recording risk.",
        "abuse_scenario": "Background audio or video surveillance.",
        "recommendation": "Restrict camera/mic to 'While using the app' and audit background activity.",
    },
    {
        "id": "device_admin_plus_accessibility",
        "title": "Device Administrator + Accessibility Service",
        "severity": "critical",
        "score_bonus": 25,
        "required_categories": ["device_admin", "accessibility"],
        "explanation": "Device Admin paired with Accessibility Service enables excessive device control and resistance to removal.",
        "abuse_scenario": "Preventing uninstallation and manipulating system settings.",
        "recommendation": "Revoke Device Admin and Accessibility privileges, then consider uninstalling the app.",
    },
    {
        "id": "background_location_internet",
        "title": "Background Location + Internet",
        "severity": "high",
        "score_bonus": 15,
        "required_permissions": ["android.permission.ACCESS_BACKGROUND_LOCATION", "android.permission.INTERNET"],
        "explanation": "Background location access paired with internet enables continuous location reporting.",
        "abuse_scenario": "Covert real-time movement tracking.",
        "recommendation": "Change location permission from 'Allow all the time' to 'While using the app'.",
    },
]

_LOCK = Lock()
_HISTORY: dict[str, dict[str, Any]] = {}


def reset_auditor_store() -> None:
    with _LOCK:
        _HISTORY.clear()


def _parse_json_report(raw_bytes: bytes) -> dict[str, Any]:
    if not raw_bytes:
        raise ValueError("Uploaded permission report is empty.")
    if len(raw_bytes) > MAX_REPORT_BYTES:
        raise ValueError("Uploaded permission report exceeds the 2 MB maximum size.")
    try:
        data = json.loads(raw_bytes.decode("utf-8-sig"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError(f"Malformed JSON permission report: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("applications"), list):
        raise ValueError("Report must be a JSON object containing an 'applications' array.")
    return data


def analyze_application(app_entry: dict[str, Any]) -> dict[str, Any]:
    app_name = str(app_entry.get("appName") or app_entry.get("name") or "Unknown Application").strip()
    package_name = str(app_entry.get("packageName") or app_entry.get("package") or "unknown.package").strip()

    requested = sorted({str(p).strip() for p in (app_entry.get("requestedPermissions") or []) if str(p).strip()})
    granted = sorted({str(p).strip() for p in (app_entry.get("grantedPermissions") or []) if str(p).strip()})
    all_perms = sorted(set(requested) | set(granted))
    granted_set = set(granted)

    breakdown: list[dict[str, Any]] = []
    categories_granted: set[str] = set()
    categories_all: set[str] = set()
    base_score = 0.0

    for perm in all_perms:
        meta = PERMISSION_CATALOG.get(perm)
        is_granted = perm in granted_set
        if meta:
            categories_all.add(meta["category"])
            if is_granted:
                categories_granted.add(meta["category"])
                base_score += meta["weight"]
            else:
                base_score += meta["weight"] * 0.35
            breakdown.append(
                {
                    "permission": perm,
                    "name": meta["name"],
                    "category": meta["category"],
                    "sensitivity": meta["sensitivity"],
                    "status": "granted" if is_granted else "requested_only",
                    "description": meta["description"],
                    "recommendation": meta["recommendation"],
                }
            )
        else:
            breakdown.append(
                {
                    "permission": perm,
                    "name": perm.split(".")[-1],
                    "category": "other",
                    "sensitivity": "unknown",
                    "status": "granted" if is_granted else "requested_only",
                    "description": "Custom or uncatalogued Android permission.",
                    "recommendation": "Verify this permission only if the app is from an untrusted source.",
                }
            )

    findings: list[dict[str, Any]] = []
    combo_bonus = 0
    seen_rules: set[str] = set()

    for rule in COMBINATION_RULES:
        if rule["id"] in seen_rules:
            continue
        matched = False
        if "required_categories" in rule:
            req_cats = set(rule["required_categories"])
            if req_cats.issubset(categories_granted):
                matched = True
                confidence = "high"
            elif req_cats.issubset(categories_all):
                matched = True
                confidence = "medium"
            else:
                confidence = "low"
        elif "required_permissions" in rule:
            req_perms = set(rule["required_permissions"])
            if req_perms.issubset(granted_set):
                matched = True
                confidence = "high"
            elif req_perms.issubset(set(all_perms)):
                matched = True
                confidence = "medium"
            else:
                confidence = "low"
        else:
            confidence = "low"

        if matched:
            seen_rules.add(rule["id"])
            bonus = rule["score_bonus"] if confidence == "high" else int(round(rule["score_bonus"] * 0.5))
            combo_bonus += bonus
            findings.append(
                {
                    "rule_id": rule["id"],
                    "title": rule["title"],
                    "severity": rule["severity"],
                    "confidence": confidence,
                    "explanation": rule["explanation"],
                    "abuse_scenario": rule["abuse_scenario"],
                    "recommendation": rule["recommendation"],
                }
            )

    risk_score = min(100, int(round(base_score + combo_bonus)))
    if risk_score >= 75:
        risk_level = "Critical"
    elif risk_score >= 50:
        risk_level = "High"
    elif risk_score >= 25:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    recommendations = sorted({f["recommendation"] for f in findings})
    if not recommendations:
        recommendations = ["Continue reviewing app permissions periodically in Android Settings."]

    return {
        "app_name": app_name,
        "package_name": package_name,
        "requested_count": len(requested),
        "granted_count": len(granted),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "permission_breakdown": breakdown,
        "findings": findings,
        "recommendations": recommendations,
    }


def analyze_permission_report(
    raw_bytes: bytes,
    *,
    user_subject: str | None = None,
) -> dict[str, Any]:
    report = _parse_json_report(raw_bytes)
    apps = [analyze_application(a) for a in report["applications"] if isinstance(a, dict)]

    dist = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    for a in apps:
        dist[a["risk_level"]] += 1

    analysis_id = f"aud-{uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    result = {
        "analysis_id": analysis_id,
        "analyzed_at": now,
        "device_platform": str((report.get("device") or {}).get("platform") or "Android"),
        "summary": {
            "total_applications": len(apps),
            "apps_with_findings": sum(1 for a in apps if a["findings"]),
            "high_risk_applications": dist["High"] + dist["Critical"],
            "total_findings": sum(len(a["findings"]) for a in apps),
            "risk_distribution": dist,
        },
        "applications": apps,
        "disclaimer": (
            "Permission analysis identifies potential permission-abuse risk based on exported metadata. "
            "It cannot independently prove spyware infection or active background abuse."
        ),
    }

    if user_subject:
        with _LOCK:
            _HISTORY[analysis_id] = {**deepcopy(result), "user_subject": user_subject}
    return result


def list_analysis_history(user_subject: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [
            {
                "analysis_id": h["analysis_id"],
                "analyzed_at": h["analyzed_at"],
                "summary": h["summary"],
            }
            for h in _HISTORY.values()
            if h["user_subject"] == user_subject
        ]
    items.sort(key=lambda x: x["analyzed_at"], reverse=True)
    return items


def get_analysis_by_id(analysis_id: str, user_subject: str) -> dict[str, Any] | None:
    with _LOCK:
        h = _HISTORY.get(analysis_id)
        if not h or h["user_subject"] != user_subject:
            return None
        copy = deepcopy(h)
        copy.pop("user_subject", None)
        return copy


def delete_analysis_by_id(analysis_id: str, user_subject: str) -> bool:
    with _LOCK:
        h = _HISTORY.get(analysis_id)
        if not h or h["user_subject"] != user_subject:
            return False
        _HISTORY.pop(analysis_id, None)
        return True
