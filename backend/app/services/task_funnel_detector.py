import re

TELEGRAM_HANDLE_PATTERN = re.compile(r"@[a-zA-Z0-9_]{4,32}")
DAILY_ROI_PATTERN = re.compile(
    r"\b(?:earn|make|profit|return|income)\s*(?:rs\.?|inr|₹)?\s*(\d{3,6})\s*(?:/|per)?\s*(?:day|daily|hr|hour)\b",
    re.I,
)
PERCENT_RETURN_PATTERN = re.compile(r"\b(\d{2,3})\s*%\s*(?:daily|per day|profit|commission|bonus|return)\b", re.I)

CLONED_BRAND_LURES = {
    "youtube",
    "google maps",
    "amazon",
    "flipkart",
    "myntra",
    "meesho",
    "booking.com",
    "agoda",
    "tripadvisor",
    "oyo",
    "zomato",
    "swiggy",
    "nykaa",
    "telegram",
    "instagram",
}

STAGE_1_LURE_KEYWORDS = [
    "like youtube",
    "subscribe channel",
    "rate hotel",
    "google review",
    "part-time job",
    "part time job",
    "work from home",
    "no experience",
    "simple task",
    "daily payout",
    "instant withdrawal",
    "receptionist will pay",
    "salary code",
    "trial bonus",
]

STAGE_2_PLATFORM_PIVOT_KEYWORDS = [
    "telegram",
    "t.me/",
    "join our group",
    "contact receptionist",
    "mentor",
    "tutor",
    "merchant task",
    "work group",
    "hr manager",
    "bot",
]

STAGE_3_PREPAID_RECHARGE_KEYWORDS = [
    "prepaid task",
    "vip task",
    "welfare task",
    "recharge",
    "deposit",
    "upgrade tier",
    "merchant order",
    "commission order",
    "combination order",
    "lucky order",
    "negative balance",
    "top up",
    "top-up",
    "crypto usdt",
    "usdt",
    "trc20",
]

STAGE_4_WITHDRAWAL_LOCK_KEYWORDS = [
    "account frozen",
    "credit score low",
    "penalty fee",
    "tax to withdraw",
    "complete final order",
    "minimum withdrawal",
    "unlock funds",
    "error in task",
    "group penalty",
    "pay fine",
]


def _extract_handles(text: str, explicit_handle: str = "") -> list[str]:
    found = set(TELEGRAM_HANDLE_PATTERN.findall(text))
    cleaned_explicit = (explicit_handle or "").strip()
    if cleaned_explicit:
        if not cleaned_explicit.startswith("@"):
            cleaned_explicit = f"@{cleaned_explicit}"
        found.add(cleaned_explicit)
    return sorted(found)


def analyze_task_scam_funnel(
    message_text: str = "",
    telegram_handle: str = "",
    claimed_brand: str = "",
    promised_daily_inr: float = 0.0,
    already_paid_inr: float = 0.0,
    next_deposit_asked_inr: float = 0.0,
) -> dict:
    raw_text = (message_text or "").strip()
    if not raw_text and not telegram_handle.strip() and next_deposit_asked_inr <= 0:
        raise ValueError("Provide a job-offer message, Telegram handle, or task recharge details.")

    lower_corpus = f"{raw_text} {telegram_handle} {claimed_brand}".lower()
    handles = _extract_handles(raw_text, telegram_handle)

    risk_score = 0
    flags = []
    detected_stages = []

    stage1_hits = [kw for kw in STAGE_1_LURE_KEYWORDS if kw in lower_corpus]
    stage2_hits = [kw for kw in STAGE_2_PLATFORM_PIVOT_KEYWORDS if kw in lower_corpus]
    stage3_hits = [kw for kw in STAGE_3_PREPAID_RECHARGE_KEYWORDS if kw in lower_corpus]
    stage4_hits = [kw for kw in STAGE_4_WITHDRAWAL_LOCK_KEYWORDS if kw in lower_corpus]

    if stage1_hits:
        detected_stages.append("stage_1_initial_lure")
        risk_score += min(25, 12 + len(stage1_hits) * 4)
        flags.append(
            {
                "code": "STAGE_1_MICRO_TASK_LURE",
                "severity": "medium",
                "title": "Stage 1: Low-Effort Micro-Task Job Lure",
                "detail": f"Matched initial recruitment bait: {', '.join(sorted(set(stage1_hits)))}.",
            }
        )

    if stage2_hits or handles:
        detected_stages.append("stage_2_telegram_pivot")
        risk_score += 20
        bot_handles = [h for h in handles if "bot" in h.lower() or "hr" in h.lower() or "desk" in h.lower() or "pay" in h.lower()]
        flags.append(
            {
                "code": "STAGE_2_OFF_PLATFORM_PIVOT",
                "severity": "high" if bot_handles else "medium",
                "title": "Stage 2: Telegram / 'Receptionist' Funnel Pivot",
                "detail": (
                    f"Redirects victims off WhatsApp/SMS to Telegram handlers ({', '.join(handles) or 'group/bot'})."
                ),
            }
        )

    if stage3_hits or next_deposit_asked_inr > 0:
        detected_stages.append("stage_3_prepaid_recharge")
        risk_score += 35
        flags.append(
            {
                "code": "STAGE_3_ADVANCE_FEE_RECHARGE",
                "severity": "critical",
                "title": "Stage 3: Prepaid 'VIP / Merchant Task' Deposit Trap",
                "detail": (
                    "Legitimate employers NEVER require employees to recharge balances or pay advance deposits to unlock tasks."
                ),
            }
        )

    if stage4_hits:
        detected_stages.append("stage_4_withdrawal_extortion")
        risk_score += 40
        flags.append(
            {
                "code": "STAGE_4_WITHDRAWAL_LOCK_EXTORTION",
                "severity": "critical",
                "title": "Stage 4: Frozen Balance / 'Combination Order' Sunk-Cost Trap",
                "detail": f"Detected exit-blocking extortion cues: {', '.join(sorted(set(stage4_hits)))}.",
            }
        )

    matched_brands = sorted({b for b in CLONED_BRAND_LURES if b in lower_corpus})
    if matched_brands and (stage1_hits or stage3_hits or stage2_hits):
        risk_score += 18
        flags.append(
            {
                "code": "CLONED_BRAND_IMPERSONATION",
                "severity": "high",
                "title": f"Cloned Brand Lure ({', '.join(b.title() for b in matched_brands)})",
                "detail": "Scammers falsely impersonate major e-commerce/travel platforms to legitimize fake rating tasks.",
            }
        )

    roi_matches = DAILY_ROI_PATTERN.findall(raw_text)
    pct_matches = PERCENT_RETURN_PATTERN.findall(raw_text)
    implied_daily = max([float(promised_daily_inr or 0.0)] + [float(x) for x in roi_matches])

    if implied_daily >= 2000 or any(int(p) >= 15 for p in pct_matches):
        risk_score += 25
        flags.append(
            {
                "code": "IMPOSSIBLE_DAILY_ROI",
                "severity": "high",
                "title": "Unrealistic Daily Return / Commission Promise",
                "detail": (
                    f"Promises INR {implied_daily:,.0f}/day"
                    if implied_daily >= 2000
                    else f"Promises {max(int(p) for p in pct_matches)}% daily return/commission"
                ) + " for trivial clicks or ratings.",
            }
        )

    if already_paid_inr > 0 and next_deposit_asked_inr > already_paid_inr:
        risk_score += 20
        flags.append(
            {
                "code": "ESCALATING_DEPOSIT_MULTIPLIER",
                "severity": "critical",
                "title": "Escalating Advance-Fee Multiplier Detected",
                "detail": (
                    f"Next deposit (INR {next_deposit_asked_inr:,.0f}) exceeds prior paid amount "
                    f"(INR {already_paid_inr:,.0f}), matching sunk-cost task escalation."
                ),
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 70:
        verdict = "confirmed_task_scam_funnel"
        current_stage = detected_stages[-1] if detected_stages else "stage_3_prepaid_recharge"
        recommendation = (
            "STOP IMMEDIATELY. Do NOT recharge another rupee to 'unlock' prior deposits. "
            "Export chat screenshots, preserve UTRs, and report on 1930 / cybercrime.gov.in."
        )
    elif clamped_score >= 40:
        verdict = "high_risk_job_lure"
        current_stage = detected_stages[-1] if detected_stages else "stage_2_telegram_pivot"
        recommendation = (
            "Strong indicators of a prepaid Telegram task scam. Exit the group, block all receptionist handles, and never pay to work."
        )
    else:
        verdict = "low_risk_unverified_offer"
        current_stage = detected_stages[-1] if detected_stages else "none"
        recommendation = (
            "No overt prepaid recharge trap detected. Still verify job offers strictly on the company's official careers domain."
        )

    return {
        "risk_score": clamped_score,
        "verdict": verdict,
        "current_funnel_stage": current_stage,
        "detected_stages": detected_stages,
        "extracted_handles": handles,
        "cloned_brands": matched_brands,
        "implied_daily_inr": round(implied_daily, 2),
        "recommendation": recommendation,
        "flags": flags,
    }