from datetime import datetime, timezone
from uuid import uuid4

COERCION_TRIGGER_KEYWORDS = {
    "digital arrest",
    "cbi",
    "police",
    "customs",
    "rbi",
    "court",
    "warrant",
    "seized",
    "parcel",
    "secrecy",
    "do not tell",
    "don't tell",
    "urgent",
    "immediately",
    "within 30 minutes",
    "escrow",
    "verification fee",
    "refund",
    "kyc",
    "account block",
    "break fd",
    "fixed deposit",
}

REFLECTION_PROMPTS = [
    "Did someone on an active phone or video call instruct you to make this transfer urgently?",
    "Are you sending money to a 'government', 'RBI', 'police', or 'court verification' account?",
    "Were you told to keep this payment secret from your family or bank staff?",
    "Have you independently verified the recipient via an official phone number you looked up yourself?",
]

_COOLOFF_SESSIONS: dict[str, dict] = {}


def evaluate_transfer_cooloff(
    amount_inr: float,
    beneficiary_name: str = "",
    beneficiary_vpa_or_account: str = "",
    is_first_time_beneficiary: bool = True,
    on_active_call: bool = False,
    instructed_urgency: bool = False,
    asked_for_secrecy: bool = False,
    liquidating_savings_or_fd: bool = False,
    transfer_reason: str = "",
) -> dict:
    clean_amount = max(0.0, float(amount_inr))
    reason_text = (transfer_reason or "").strip()
    lower_reason = f"{reason_text} {beneficiary_name} {beneficiary_vpa_or_account}".lower()

    risk_score = 0
    risk_factors = []

    if clean_amount >= 100000:
        risk_score += 30
        risk_factors.append(
            {
                "code": "HIGH_VALUE_TRANSFER",
                "severity": "high",
                "title": f"High-Value Outflow (INR {clean_amount:,.2f})",
                "detail": "Transfers at or above INR 1,00,000 carry heightened irreversible loss risk on instant rails.",
            }
        )
    elif clean_amount >= 25000:
        risk_score += 15
        risk_factors.append(
            {
                "code": "ELEVATED_TRANSFER_AMOUNT",
                "severity": "medium",
                "title": f"Elevated Transfer Amount (INR {clean_amount:,.2f})",
                "detail": "Substantial single-transaction transfer warranting recipient confirmation.",
            }
        )

    if is_first_time_beneficiary:
        risk_score += 20
        risk_factors.append(
            {
                "code": "FIRST_TIME_BENEFICIARY",
                "severity": "medium",
                "title": "Unverified First-Time Beneficiary",
                "detail": "No prior settled transaction history exists with this account or VPA.",
            }
        )

    if on_active_call:
        risk_score += 30
        risk_factors.append(
            {
                "code": "ACTIVE_CALL_DURING_TRANSFER",
                "severity": "critical",
                "title": "Initiated While on an Active Voice / Video Call",
                "detail": "Live coaching during payment execution is the primary hallmark of digital arrest and tech-support scams.",
            }
        )

    if instructed_urgency:
        risk_score += 25
        risk_factors.append(
            {
                "code": "ARTIFICIAL_TIME_PRESSURE",
                "severity": "high",
                "title": "Artificial Deadline / Panic Pressure",
                "detail": "Scammers manufacture countdowns to stop you from consulting family or bank officers.",
            }
        )

    if asked_for_secrecy:
        risk_score += 30
        risk_factors.append(
            {
                "code": "ISOLATION_SECRECY_DIRECTIVE",
                "severity": "critical",
                "title": "Instructed Not to Inform Family or Bank",
                "detail": "Legitimate institutions never forbid you from speaking with relatives or branch staff.",
            }
        )

    if liquidating_savings_or_fd:
        risk_score += 25
        risk_factors.append(
            {
                "code": "EMERGENCY_SAVINGS_LIQUIDATION",
                "severity": "high",
                "title": "Sudden FD / Savings Liquidation",
                "detail": "Breaking long-term deposits for an unscheduled transfer strongly indicates external coercion.",
            }
        )

    matched_keywords = sorted(
        {kw for kw in COERCION_TRIGGER_KEYWORDS if kw in lower_reason}
    )
    if matched_keywords:
        risk_score += min(35, len(matched_keywords) * 12)
        risk_factors.append(
            {
                "code": "COERCIVE_PURPOSE_KEYWORDS",
                "severity": "critical",
                "title": "Scam Script Keywords in Transfer Purpose",
                "detail": f"Detected high-risk terms: {', '.join(matched_keywords)}.",
            }
        )

    clamped_score = min(100, risk_score)
    enforce_cooloff = clamped_score >= 45
    cooloff_seconds = 300 if enforce_cooloff else 0

    if clamped_score >= 70:
        risk_band = "critical"
        advisory = "MANDATORY 5-MINUTE COOL-OFF & GUARDIAN CHECK. Hang up any active call before proceeding."
    elif enforce_cooloff:
        risk_band = "high"
        advisory = "5-MINUTE REFLECTION PAUSE TRIGGERED. Confirm recipient identity with a trusted family guardian."
    elif clamped_score >= 20:
        risk_band = "medium"
        advisory = "Verify the beneficiary name displayed by your bank before authorizing your PIN/OTP."
    else:
        risk_band = "low"
        advisory = "Standard transfer profile. Proceed only if you personally know the recipient."

    session_id = f"CLF-{uuid4().hex[:6].upper()}"
    created_at = datetime.now(timezone.utc)

    session_record = {
        "session_id": session_id,
        "created_at": created_at.isoformat(),
        "amount_inr": round(clean_amount, 2),
        "beneficiary_name": (beneficiary_name or "Unspecified Recipient").strip(),
        "beneficiary_vpa_or_account": (beneficiary_vpa_or_account or "").strip(),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "enforce_cooloff": enforce_cooloff,
        "cooloff_duration_seconds": cooloff_seconds,
        "advisory": advisory,
        "risk_factors": risk_factors,
        "reflection_prompts": REFLECTION_PROMPTS,
        "guardian_check_status": "pending" if enforce_cooloff else "not_required",
        "guardian_contact": None,
        "decision": "held_for_reflection" if enforce_cooloff else "cleared",
    }

    _COOLOFF_SESSIONS[session_id] = session_record
    return session_record


def request_guardian_verification(
    session_id: str,
    guardian_name: str,
    guardian_phone: str,
) -> dict:
    clean_id = (session_id or "").strip().upper()
    session = _COOLOFF_SESSIONS.get(clean_id)
    if not session:
        raise ValueError("Cool-off session not found")

    g_name = (guardian_name or "").strip()
    g_phone = (guardian_phone or "").strip()
    if not g_name or not g_phone:
        raise ValueError("Guardian name and phone are required")

    session["guardian_check_status"] = "ping_dispatched"
    session["guardian_contact"] = {
        "name": g_name,
        "phone": g_phone,
        "dispatched_at": datetime.now(timezone.utc).isoformat(),
        "summary_sent": (
            f"KshemOS Cool-Off Alert: Transfer of INR {session['amount_inr']:,.2f} "
            f"to {session['beneficiary_name']} flagged at risk {session['risk_score']}/100."
        ),
    }
    return session


def record_cooloff_outcome(
    session_id: str,
    action: str,
    guardian_confirmed: bool = False,
) -> dict:
    clean_id = (session_id or "").strip().upper()
    session = _COOLOFF_SESSIONS.get(clean_id)
    if not session:
        raise ValueError("Cool-off session not found")

    normalized_action = (action or "").strip().lower()
    if normalized_action == "abort":
        session["decision"] = "aborted_by_user"
        session["resolved_at"] = datetime.now(timezone.utc).isoformat()
        return session

    if normalized_action == "proceed":
        if session["risk_band"] == "critical" and not guardian_confirmed:
            raise ValueError(
                "Critical-risk transfers require guardian verification acknowledgement before release."
            )
        session["decision"] = "released_after_reflection"
        session["guardian_check_status"] = (
            "verified" if guardian_confirmed else session["guardian_check_status"]
        )
        session["resolved_at"] = datetime.now(timezone.utc).isoformat()
        return session

    raise ValueError("Action must be 'abort' or 'proceed'")


def evaluate_beneficiary_cooloff_with_graph(
    beneficiary_vpa_or_account: str,
    amount_inr: float = 0.0,
    on_active_call: bool = False,
) -> dict:
    """
    Cross-check target VPA/account against fraud_graph.py and reputation_registry.py
    to recommend cooloff_seconds (900s to 7200s), risk rationale, and a 3-question
    scam self-check.
    """
    target = (beneficiary_vpa_or_account or "").strip()
    graph_flagged = False
    mule_prob = 0.0
    rep_flagged = False

    try:
        from app.services.fraud_graph import get_ring_info
        ring = get_ring_info(target)
        graph_flagged = bool(ring.get("is_flagged"))
        mule_prob = float(ring.get("mule_probability", 0.0))
    except Exception:
        pass

    try:
        from app.services import reputation_registry
        if hasattr(reputation_registry, "lookup_reputation"):
            rep = reputation_registry.lookup_reputation(target)
            rep_flagged = bool(rep and rep.get("is_flagged"))
    except Exception:
        pass

    if graph_flagged or mule_prob >= 0.7 or rep_flagged:
        cooloff_seconds = 7200  # 2 hours
        rationale = f"Target '{target}' is flagged in the Fraud Graph (mule_prob={mule_prob:.2f}) or Reputation Registry."
    elif on_active_call or amount_inr >= 50000:
        cooloff_seconds = 900  # 15 minutes
        rationale = f"High-velocity / active-call transfer of ₹{amount_inr:,.2f} to unverified beneficiary."
    else:
        cooloff_seconds = 0
        rationale = "No high-risk graph or reputation indicators detected."

    return {
        "beneficiary_vpa_or_account": target,
        "cooloff_seconds": cooloff_seconds,
        "graph_flagged": graph_flagged,
        "mule_probability": mule_prob,
        "reputation_flagged": rep_flagged,
        "risk_rationale": rationale,
        "scam_self_check": REFLECTION_PROMPTS[:3],
    }