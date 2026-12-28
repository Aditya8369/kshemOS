"""Digital Emergency Preparedness Planner service."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

VALID_ASSET_CATEGORIES = {
    "email",
    "banking",
    "social_media",
    "government_id",
    "cloud_storage",
    "device",
    "domain_website",
    "other",
}

VALID_IMPORTANCE_LEVELS = {"critical", "high", "medium", "low"}

FORBIDDEN_SECRET_KEYS = {
    "password", "passwd", "pwd", "otp", "pin", "private_key", "secret",
    "token", "access_token", "recovery_code", "recovery_codes", "cvv", "seed_phrase",
}

EMERGENCY_PLANS: dict[str, dict[str, Any]] = {
    "account_compromise": {
        "id": "account_compromise",
        "title": "Account Compromise",
        "description": "Proactive steps to secure primary email, social, and cloud accounts before an intrusion.",
        "official_resources": [
            {"label": "National Cyber Crime Reporting Portal", "url": "https://cybercrime.gov.in/"},
        ],
        "checklist": [
            {"id": "ac_1", "label": "Confirm recovery email address is up to date"},
            {"id": "ac_2", "label": "Enable app-based MFA on primary email account"},
            {"id": "ac_3", "label": "Document how to revoke active sessions on key accounts"},
        ],
    },
    "sim_swap_ato": {
        "id": "sim_swap_ato",
        "title": "SIM Swap and Account Takeover",
        "description": "Preparation to minimize exposure if mobile network service or SIM control is lost.",
        "official_resources": [
            {"label": "National Cybercrime Helpline (1930)", "url": "tel:1930"},
            {"label": "Sanchar Saathi Portal", "url": "https://sancharsaathi.gov.in/"},
        ],
        "checklist": [
            {"id": "ss_1", "label": "Save official carrier customer-care contact separately"},
            {"id": "ss_2", "label": "Move critical accounts from SMS OTP to authenticator-app MFA"},
            {"id": "ss_3", "label": "Register at least one trusted emergency contact"},
        ],
    },
    "financial_fraud": {
        "id": "financial_fraud",
        "title": "Financial Fraud",
        "description": "Prepare bank emergency numbers and transaction-limit settings in advance.",
        "official_resources": [
            {"label": "National Cybercrime Helpline (1930)", "url": "tel:1930"},
            {"label": "National Cyber Crime Reporting Portal", "url": "https://cybercrime.gov.in/"},
        ],
        "checklist": [
            {"id": "ff_1", "label": "Record official bank card-block helpline numbers (non-secret)"},
            {"id": "ff_2", "label": "Enable instant transaction alerts via SMS and email"},
            {"id": "ff_3", "label": "Set sensible daily UPI and card transaction limits"},
        ],
    },
    "identity_theft": {
        "id": "identity_theft",
        "title": "Identity Theft",
        "description": "Protect Aadhaar, PAN, and government identity services against unauthorized misuse.",
        "official_resources": [
            {"label": "UIDAI myAadhaar Portal", "url": "https://myaadhaar.uidai.gov.in/"},
        ],
        "checklist": [
            {"id": "it_1", "label": "Know how to lock Aadhaar biometrics on myAadhaar"},
            {"id": "it_2", "label": "Periodically verify mobile numbers linked to your ID"},
            {"id": "it_3", "label": "Store masked copies of key IDs securely offline"},
        ],
    },
    "lost_stolen_device": {
        "id": "lost_stolen_device",
        "title": "Lost or Stolen Device",
        "description": "Ensure remote lock, wipe, and backup readiness for personal phones and laptops.",
        "official_resources": [
            {"label": "CEIR / Sanchar Saathi Device Blocking", "url": "https://sancharsaathi.gov.in/"},
        ],
        "checklist": [
            {"id": "ld_1", "label": "Enable Find My Device / Find My iPhone"},
            {"id": "ld_2", "label": "Confirm full-disk encryption and strong screen lock"},
            {"id": "ld_3", "label": "Maintain offline backup of device IMEI/serial numbers"},
        ],
    },
    "data_loss_recovery": {
        "id": "data_loss_recovery",
        "title": "Data Loss and Account Recovery",
        "description": "Backup critical documents and prepare alternative recovery pathways.",
        "official_resources": [
            {"label": "National Cyber Crime Reporting Portal", "url": "https://cybercrime.gov.in/"},
        ],
        "checklist": [
            {"id": "dl_1", "label": "Verify automated cloud/offline backups for important files"},
            {"id": "dl_2", "label": "Test restoring a sample backup file"},
            {"id": "dl_3", "label": "Document account recovery instructions without secrets"},
        ],
    },
}

_LOCK = Lock()
_ASSETS: dict[str, dict[str, Any]] = {}
_PLAN_PROGRESS: dict[tuple[str, str], dict[str, Any]] = {}
_REVIEWS: list[dict[str, Any]] = []


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def reset_preparedness_store() -> None:
    with _LOCK:
        _ASSETS.clear()
        _PLAN_PROGRESS.clear()
        _REVIEWS.clear()


def mask_identifier(value: str | None) -> str | None:
    if not value:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if "@" in raw:
        local, domain = raw.split("@", 1)
        return f"{local[:2]}***@{domain}" if len(local) > 2 else f"***@{domain}"
    if len(raw) <= 4:
        return "****"
    return f"{'*' * (len(raw) - 4)}{raw[-4:]}"


def _reject_forbidden_secrets(payload: dict[str, Any]) -> None:
    bad = [k for k in payload.keys() if k.lower() in FORBIDDEN_SECRET_KEYS]
    if bad:
        raise ValueError(
            f"Secret fields are not permitted in the preparedness planner: {', '.join(bad)}."
        )


def create_asset(user_subject: str, payload: dict[str, Any]) -> dict[str, Any]:
    _reject_forbidden_secrets(payload)
    name = (payload.get("name") or "").strip()
    category = (payload.get("category") or "other").strip().lower()
    if not name:
        raise ValueError("Asset name is required.")
    if category not in VALID_ASSET_CATEGORIES:
        raise ValueError(f"Unsupported asset category '{category}'.")
    importance = (payload.get("importance") or "medium").strip().lower()
    if importance not in VALID_IMPORTANCE_LEVELS:
        raise ValueError(f"Unsupported importance level '{importance}'.")

    now = _now_iso()
    with _LOCK:
        for existing in _ASSETS.values():
            if (
                existing["user_subject"] == user_subject
                and existing["name"].lower() == name.lower()
                and existing["category"] == category
            ):
                raise ValueError(f"Asset '{name}' already exists in category '{category}'.")

        asset_id = f"asset-{uuid4().hex[:12]}"
        record = {
            "id": asset_id,
            "user_subject": user_subject,
            "name": name,
            "category": category,
            "identifier": (payload.get("identifier") or "").strip() or None,
            "recovery_email": (payload.get("recovery_email") or "").strip() or None,
            "recovery_phone": (payload.get("recovery_phone") or "").strip() or None,
            "recovery_configured": bool(payload.get("recovery_configured", False)),
            "mfa_enabled": bool(payload.get("mfa_enabled", False)),
            "backup_configured": bool(payload.get("backup_configured", False)),
            "importance": importance,
            "notes": (payload.get("notes") or "").strip()[:500] or None,
            "last_reviewed_at": payload.get("last_reviewed_at") or datetime.now(timezone.utc).date().isoformat(),
            "created_at": now,
            "updated_at": now,
        }
        _ASSETS[asset_id] = record
        out = deepcopy(record)
        out.pop("user_subject", None)
        return out


def list_assets(user_subject: str, *, category: str = "", q: str = "") -> list[dict[str, Any]]:
    cat = (category or "").strip().lower()
    query = (q or "").strip().lower()
    with _LOCK:
        items = []
        for rec in _ASSETS.values():
            if rec["user_subject"] != user_subject:
                continue
            if cat and rec["category"] != cat:
                continue
            if query and query not in rec["name"].lower() and query not in (rec["notes"] or "").lower():
                continue
            copy = deepcopy(rec)
            copy.pop("user_subject", None)
            items.append(copy)
    return items


def update_asset(user_subject: str, asset_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
    _reject_forbidden_secrets(updates)
    with _LOCK:
        rec = _ASSETS.get(asset_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        for key in ("name", "identifier", "recovery_email", "recovery_phone", "notes", "last_reviewed_at"):
            if key in updates and updates[key] is not None:
                rec[key] = str(updates[key]).strip()[:500] or None
        if "category" in updates and updates["category"] in VALID_ASSET_CATEGORIES:
            rec["category"] = updates["category"]
        if "importance" in updates and updates["importance"] in VALID_IMPORTANCE_LEVELS:
            rec["importance"] = updates["importance"]
        for bool_key in ("recovery_configured", "mfa_enabled", "backup_configured"):
            if bool_key in updates and updates[bool_key] is not None:
                rec[bool_key] = bool(updates[bool_key])
        rec["updated_at"] = _now_iso()
        out = deepcopy(rec)
        out.pop("user_subject", None)
        return out


def delete_asset(user_subject: str, asset_id: str) -> bool:
    with _LOCK:
        rec = _ASSETS.get(asset_id)
        if not rec or rec["user_subject"] != user_subject:
            return False
        _ASSETS.pop(asset_id, None)
        return True


def list_plans_with_progress(user_subject: str) -> list[dict[str, Any]]:
    plans = []
    with _LOCK:
        for pid, tpl in EMERGENCY_PLANS.items():
            prog = _PLAN_PROGRESS.get((user_subject, pid), {})
            completed_ids = list(prog.get("completed_item_ids", []))
            notes = prog.get("notes", "")
            total = len(tpl["checklist"])
            done = sum(1 for item in tpl["checklist"] if item["id"] in completed_ids)
            plans.append(
                {
                    **deepcopy(tpl),
                    "completed_item_ids": completed_ids,
                    "completed_count": done,
                    "total_count": total,
                    "is_complete": total > 0 and done == total,
                    "notes": notes,
                    "updated_at": prog.get("updated_at"),
                }
            )
    return plans


def get_plan_with_progress(user_subject: str, plan_id: str) -> dict[str, Any] | None:
    for p in list_plans_with_progress(user_subject):
        if p["id"] == plan_id:
            return p
    return None


def update_plan_progress(
    user_subject: str,
    plan_id: str,
    *,
    completed_item_ids: list[str] | None = None,
    notes: str | None = None,
) -> dict[str, Any] | None:
    tpl = EMERGENCY_PLANS.get(plan_id)
    if not tpl:
        return None
    valid_ids = {i["id"] for i in tpl["checklist"]}
    with _LOCK:
        key = (user_subject, plan_id)
        entry = _PLAN_PROGRESS.setdefault(key, {"completed_item_ids": [], "notes": "", "updated_at": None})
        if completed_item_ids is not None:
            entry["completed_item_ids"] = sorted({i for i in completed_item_ids if i in valid_ids})
        if notes is not None:
            entry["notes"] = str(notes).strip()[:1000]
        entry["updated_at"] = _now_iso()
    return get_plan_with_progress(user_subject, plan_id)


def record_review(user_subject: str, *, notes: str = "") -> dict[str, Any]:
    review = {
        "id": f"rev-{uuid4().hex[:12]}",
        "user_subject": user_subject,
        "notes": (notes or "").strip()[:500],
        "reviewed_at": _now_iso(),
    }
    with _LOCK:
        _REVIEWS.insert(0, review)
    out = deepcopy(review)
    out.pop("user_subject", None)
    return out


def compute_readiness_and_dashboard(user_subject: str) -> dict[str, Any]:
    assets = list_assets(user_subject)
    plans = list_plans_with_progress(user_subject)
    with _LOCK:
        user_reviews = [r for r in _REVIEWS if r["user_subject"] == user_subject]
    last_review = user_reviews[0]["reviewed_at"] if user_reviews else None

    total_assets = len(assets)
    assets_recovery_ok = sum(1 for a in assets if a["recovery_configured"])
    assets_mfa_ok = sum(1 for a in assets if a["mfa_enabled"])
    assets_needing_attention = sum(1 for a in assets if not (a["recovery_configured"] and a["mfa_enabled"]))

    total_items = sum(p["total_count"] for p in plans)
    completed_items = sum(p["completed_count"] for p in plans)
    completed_plans = sum(1 for p in plans if p["is_complete"])

    # Transparent, real-data completeness score (not an attack probability)
    checklist_pct = (completed_items / total_items) if total_items > 0 else 0.0
    asset_pct = (
        ((assets_recovery_ok + assets_mfa_ok) / (total_assets * 2))
        if total_assets > 0
        else 0.0
    )
    score = int(round((checklist_pct * 60 + asset_pct * 40))) if (total_assets > 0 or completed_items > 0) else 0

    recommendations: list[str] = []
    if total_assets == 0:
        recommendations.append("Add your critical email, banking, and identity accounts to your inventory.")
    if total_assets > 0 and assets_mfa_ok < total_assets:
        recommendations.append(f"Enable MFA on {total_assets - assets_mfa_ok} asset(s) missing multi-factor authentication.")
    if total_assets > 0 and assets_recovery_ok < total_assets:
        recommendations.append(f"Configure recovery email/phone on {total_assets - assets_recovery_ok} asset(s).")
    if completed_items < total_items:
        recommendations.append(f"Complete the remaining {total_items - completed_items} preparedness checklist item(s).")

    return {
        "preparedness_score": score,
        "scoring_explanation": (
            "Preparedness completeness is calculated from actual persisted data: "
            "60% from completed emergency checklist items and 40% from assets with MFA and recovery configured. "
            "This does not represent the probability of an attack."
        ),
        "total_assets": total_assets,
        "assets_with_recovery": assets_recovery_ok,
        "assets_with_mfa": assets_mfa_ok,
        "assets_requiring_attention": assets_needing_attention,
        "completed_plans": completed_plans,
        "total_plans": len(plans),
        "completed_checklist_items": completed_items,
        "pending_checklist_items": total_items - completed_items,
        "last_review_at": last_review,
        "recommendations": recommendations,
    }


def export_preparedness_plan(user_subject: str) -> dict[str, Any]:
    assets = list_assets(user_subject)
    masked_assets = [
        {
            "name": a["name"],
            "category": a["category"],
            "importance": a["importance"],
            "identifier_masked": mask_identifier(a.get("identifier")),
            "recovery_email_masked": mask_identifier(a.get("recovery_email")),
            "recovery_phone_masked": mask_identifier(a.get("recovery_phone")),
            "recovery_configured": a["recovery_configured"],
            "mfa_enabled": a["mfa_enabled"],
            "backup_configured": a["backup_configured"],
            "last_reviewed_at": a["last_reviewed_at"],
        }
        for a in assets
    ]
    return {
        "export_type": "kshemos_digital_emergency_preparedness_plan",
        "exported_at": _now_iso(),
        "dashboard": compute_readiness_and_dashboard(user_subject),
        "assets": masked_assets,
        "plans": list_plans_with_progress(user_subject),
        "security_note": "Sensitive identifiers are masked. Passwords, OTPs, private keys, and recovery codes are never stored or exported.",
    }
