GROOMING_STAGE_DEFINITIONS = [
    {
        "stage_key": "stage_1_love_bombing_pivot",
        "order": 1,
        "label": "Stage 1: Love-Bombing & Off-Platform Pivot",
        "weight": 18,
        "keywords": [
            "wrong number",
            "destiny",
            "fate",
            "soulmate",
            "move to whatsapp",
            "move to telegram",
            "switch to telegram",
            "delete the app",
            "my private number",
            "only trust you",
            "never felt this way",
            "secret between us",
            "busy with my uncle",
            "singapore",
            "london",
            "hong kong",
        ],
        "explanation": "Scammer builds rapid emotional rapport and quickly migrates conversation from dating/social apps to encrypted WhatsApp or Telegram.",
    },
    {
        "stage_key": "stage_2_wealth_flexing",
        "order": 2,
        "label": "Stage 2: Lifestyle Flexing & Insider Trading Hook",
        "weight": 22,
        "keywords": [
            "my uncle taught me",
            "financial analyst",
            "insider signal",
            "short-term node",
            "guaranteed profit",
            "passive income",
            "gold futures",
            "crypto arbitrage",
            "mt5",
            "metatrader",
            "liquidity mining",
            "defi node",
            "15% daily",
            "20% profit",
            "screenshot of my profit",
            "trading window",
        ],
        "explanation": "Introduces fabricated screenshots of effortless crypto/forex wealth and offers to 'mentor' the victim using a private insider strategy.",
    },
    {
        "stage_key": "stage_3_simulated_withdrawal",
        "order": 3,
        "label": "Stage 3: Bait Deposit & Simulated Small Withdrawal",
        "weight": 26,
        "keywords": [
            "start with small",
            "just 100 usdt",
            "just 5000",
            "test withdrawal",
            "withdrew successfully",
            "saw profit immediately",
            "try once",
            "add more capital",
            "bigger lot size",
            "vip pool",
            "borrow from friends",
            "break your fd",
            "take a personal loan",
            "double your return",
        ],
        "explanation": "Uses a cloned trading dashboard to display fake gains and allows one small 'test withdrawal' to convince the victim to liquidate savings.",
    },
    {
        "stage_key": "stage_4_frozen_tax_extortion",
        "order": 4,
        "label": "Stage 4: Frozen Account, Tax & Verification Fee Demand",
        "weight": 34,
        "keywords": [
            "account frozen",
            "withdrawal frozen",
            "pay tax first",
            "capital gains tax",
            "20% tax",
            "30% tax",
            "anti-money laundering",
            "aml fee",
            "security deposit to withdraw",
            "gas fee to release",
            "verification deposit",
            "margin call",
            "risk control",
            "penalty before payout",
        ],
        "explanation": "Blocks withdrawal of fabricated profits and demands escalating upfront 'taxes', 'AML fees', or 'verification deposits' until funds are exhausted.",
    },
]


def analyze_grooming_timeline(
    conversation_entries: list[dict] | None = None,
    raw_transcript: str = "",
    days_elapsed: int = 0,
    total_deposited_inr: float = 0.0,
) -> dict:
    entries = []
    if conversation_entries:
        for idx, item in enumerate(conversation_entries, start=1):
            text = (item.get("message") or "").strip()
            if not text:
                continue
            entries.append(
                {
                    "day": int(item.get("day", idx)),
                    "sender": (item.get("sender") or "Contact").strip(),
                    "message": text,
                }
            )
    elif (raw_transcript or "").strip():
        for idx, line in enumerate(raw_transcript.splitlines(), start=1):
            cleaned = line.strip()
            if cleaned:
                entries.append(
                    {
                        "day": idx,
                        "sender": f"Log #{idx}",
                        "message": cleaned,
                    }
                )

    if not entries:
        raise ValueError("Provide conversation timeline entries or a chat transcript to analyze.")

    stage_hits: dict[str, set[str]] = {s["stage_key"]: set() for s in GROOMING_STAGE_DEFINITIONS}
    annotated_timeline = []
    cumulative_score = 0

    for entry in entries:
        lower_msg = entry["message"].lower()
        matched_in_entry = []

        for stage in GROOMING_STAGE_DEFINITIONS:
            hits = [kw for kw in stage["keywords"] if kw in lower_msg]
            if hits:
                stage_hits[stage["stage_key"]].update(hits)
                matched_in_entry.append(stage["stage_key"])

        entry_delta = 0
        for stage_key in set(matched_in_entry):
            stage_def = next(s for s in GROOMING_STAGE_DEFINITIONS if s["stage_key"] == stage_key)
            if entry["day"] <= 7 or stage_def["order"] >= 3:
                entry_delta += int(stage_def["weight"] * 0.45)

        cumulative_score = min(100, cumulative_score + entry_delta)
        annotated_timeline.append(
            {
                **entry,
                "triggered_stages": sorted(set(matched_in_entry)),
                "cumulative_risk": cumulative_score,
            }
        )

    detected_stages = []
    base_stage_score = 0
    for stage in GROOMING_STAGE_DEFINITIONS:
        hits = sorted(stage_hits[stage["stage_key"]])
        if hits:
            base_stage_score += stage["weight"]
            detected_stages.append(
                {
                    "stage_key": stage["stage_key"],
                    "order": stage["order"],
                    "label": stage["label"],
                    "weight": stage["weight"],
                    "matched_keywords": hits,
                    "explanation": stage["explanation"],
                }
            )

    escalation_bonus = 0
    if len(detected_stages) >= 3:
        escalation_bonus += 15
    if total_deposited_inr >= 50000 and stage_hits["stage_4_frozen_tax_extortion"]:
        escalation_bonus += 12

    final_score = min(100, max(base_stage_score + escalation_bonus, cumulative_score))
    highest_stage = detected_stages[-1]["stage_key"] if detected_stages else "none"

    if final_score >= 70:
        verdict = "active_pig_butchering_grooming"
        recommendation = (
            "CRITICAL PIG-BUTCHERING ESCALATION DETECTED. Do NOT deposit any 'tax', 'AML', or 'unlock' fee—"
            "the displayed profits on the app are completely fabricated. Cease contact, preserve chat logs/wallet hashes, and report on 1930 / cybercrime.gov.in."
        )
    elif final_score >= 40:
        verdict = "high_risk_investment_grooming"
        recommendation = (
            "Multiple romance/crypto grooming stages matched. Never install MT5/third-party APK trading apps "
            "or move funds based on an online acquaintance's insider tips."
        )
    elif final_score >= 20:
        verdict = "early_pivot_warning"
        recommendation = (
            "Early off-platform pivot or wealth-flexing cues detected. Refuse financial advice from online-only contacts."
        )
    else:
        verdict = "low_grooming_risk"
        recommendation = "No structured pig-butchering progression detected in the submitted timeline."

    effective_days = max(int(days_elapsed or 0), max((e["day"] for e in entries), default=1))

    return {
        "escalation_risk_score": final_score,
        "verdict": verdict,
        "highest_stage_reached": highest_stage,
        "stages_detected_count": len(detected_stages),
        "days_span": effective_days,
        "total_deposited_inr": round(max(0.0, float(total_deposited_inr)), 2),
        "recommendation": recommendation,
        "detected_stages": detected_stages,
        "timeline": annotated_timeline,
    }