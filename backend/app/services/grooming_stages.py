from datetime import date, datetime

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


_STAGE_ORDER_MAP = {s["stage_key"]: s["order"] for s in GROOMING_STAGE_DEFINITIONS}

_STAGE_INTERVENTIONS = {
    "stage_1_love_bombing_pivot": {
        "priority": "medium",
        "action": "Keep communication on the original platform and avoid sharing personal contact details.",
        "rationale": "Off-platform migration cues are an early indicator associated with grooming funnels, though not proof of fraud on their own.",
    },
    "stage_2_wealth_flexing": {
        "priority": "high",
        "action": "Do not install suggested trading apps/APKs or rely on unsolicited profit screenshots.",
        "rationale": "Trust-building paired with insider-return claims mirrors stage-2 pig-butchering patterns.",
    },
    "stage_3_simulated_withdrawal": {
        "priority": "high",
        "action": "Stop depositing funds and do not borrow money or liquidate fixed deposits to chase small test withdrawals.",
        "rationale": "Small-profit bait withdrawals are commonly used to encourage larger crypto or fiat deposits.",
    },
    "stage_4_frozen_tax_extortion": {
        "priority": "critical",
        "action": "Refuse all tax/AML/verification-fee demands, preserve chat logs and transaction hashes, and report on 1930 or cybercrime.gov.in.",
        "rationale": "Upfront unlock or tax demands on blocked balances are strongly indicative of active withdrawal extortion.",
    },
}


def _parse_event_date(raw_date: str | None) -> date | None:
    if not raw_date or not raw_date.strip():
        return None
    cleaned = raw_date.strip()
    try:
        return date.fromisoformat(cleaned[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(cleaned.replace("Z", "+00:00")).date()
        except ValueError as exc:
            raise ValueError(f"Invalid event_date format: {raw_date!r}. Expected ISO-8601 date.") from exc


def detect_grooming_progression(
    conversation_entries: list[dict] | None = None,
    raw_transcript: str = "",
    days_elapsed: int = 0,
    total_deposited_inr: float = 0.0,
) -> dict:
    """Analyze dated interaction events for multi-stage grooming progression and velocity.

    Distinguishes observed keyword hits and chronological order from inferred risk
    and never treats an isolated keyword as definitive proof of fraud.
    """
    normalized_entries: list[dict] = []
    input_was_out_of_order = False

    if conversation_entries:
        parsed_rows: list[tuple[date | None, int, int, dict]] = []
        for idx, item in enumerate(conversation_entries, start=1):
            text = (item.get("message") or "").strip()
            if not text:
                continue
            event_dt = _parse_event_date(item.get("event_date"))
            explicit_day = int(item.get("day", idx))
            parsed_rows.append(
                (
                    event_dt,
                    explicit_day,
                    idx,
                    {
                        "sender": (item.get("sender") or "Contact").strip(),
                        "message": text,
                        "event_date": event_dt.isoformat() if event_dt else None,
                    },
                )
            )

        if not parsed_rows:
            raise ValueError("Provide conversation timeline entries or a chat transcript to analyze.")

        dated_values = [row[0] for row in parsed_rows if row[0] is not None]
        if dated_values and len(dated_values) == len(parsed_rows):
            original_order = [row[2] for row in parsed_rows]
            sorted_rows = sorted(parsed_rows, key=lambda r: (r[0], r[2]))
            input_was_out_of_order = [r[2] for r in sorted_rows] != original_order
            origin_date = sorted_rows[0][0]
            assert origin_date is not None
            for event_dt, _explicit_day, _idx, payload in sorted_rows:
                assert event_dt is not None
                day_offset = (event_dt - origin_date).days + 1
                normalized_entries.append({**payload, "day": max(1, day_offset)})
        else:
            original_days = [row[1] for row in parsed_rows]
            sorted_rows = sorted(parsed_rows, key=lambda r: (r[1], r[2]))
            input_was_out_of_order = [r[1] for r in sorted_rows] != original_days
            for _event_dt, explicit_day, _idx, payload in sorted_rows:
                normalized_entries.append({**payload, "day": max(1, explicit_day)})

    base_result = analyze_grooming_timeline(
        conversation_entries=normalized_entries if normalized_entries else None,
        raw_transcript=raw_transcript,
        days_elapsed=days_elapsed,
        total_deposited_inr=total_deposited_inr,
    )

    first_seen_day: dict[str, int] = {}
    for entry in base_result["timeline"]:
        for stage_key in entry["triggered_stages"]:
            first_seen_day.setdefault(stage_key, entry["day"])

    ordered_first_seen = sorted(
        first_seen_day.items(),
        key=lambda item: (item[1], _STAGE_ORDER_MAP[item[0]]),
    )
    transitions = []
    for (prev_stage, prev_day), (next_stage, next_day) in zip(
        ordered_first_seen, ordered_first_seen[1:]
    ):
        prev_ord = _STAGE_ORDER_MAP[prev_stage]
        next_ord = _STAGE_ORDER_MAP[next_stage]
        if next_ord == prev_ord + 1:
            relation = "forward_progression"
        elif next_ord > prev_ord + 1:
            relation = "skipped_stage"
        else:
            relation = "non_linear"
        transitions.append(
            {
                "from_stage": prev_stage,
                "to_stage": next_stage,
                "delta_days": max(0, next_day - prev_day),
                "relation": relation,
            }
        )

    days_span = max(1, int(base_result["days_span"]))
    stages_count = int(base_result["stages_detected_count"])
    stages_per_day = round(stages_count / days_span, 3)

    is_ordered_progression = False
    if stages_count >= 2:
        orders = [_STAGE_ORDER_MAP[stage] for stage, _ in ordered_first_seen]
        is_ordered_progression = all(a < b for a, b in zip(orders, orders[1:]))

    if stages_count == 0:
        velocity_band = "none"
    elif stages_count == 1:
        velocity_band = "single_stage"
    elif stages_per_day >= 0.5:
        velocity_band = "rapid"
    elif stages_per_day >= 0.2:
        velocity_band = "accelerated"
    else:
        velocity_band = "gradual"

    velocity_score = 0
    if stages_count >= 2:
        velocity_score = min(
            100,
            int(round(min(stages_per_day, 1.0) * 60))
            + (20 if is_ordered_progression else 0)
            + (20 if stages_count >= 3 else 0),
        )

    interventions = []
    for stage in base_result["detected_stages"]:
        template = _STAGE_INTERVENTIONS.get(stage["stage_key"])
        if template:
            interventions.append(
                {
                    "stage_key": stage["stage_key"],
                    "priority": template["priority"],
                    "action": template["action"],
                    "rationale": template["rationale"],
                }
            )
    if not interventions:
        interventions.append(
            {
                "stage_key": "none",
                "priority": "info",
                "action": "Continue normal verification before sending money to any online contact.",
                "rationale": "No multi-stage grooming pattern was observed in the provided timeline.",
            }
        )

    return {
        **base_result,
        "input_was_out_of_order": input_was_out_of_order,
        "progression_velocity": {
            "stages_per_day": stages_per_day,
            "velocity_band": velocity_band,
            "velocity_score": velocity_score,
            "is_ordered_progression": is_ordered_progression,
            "first_seen_order": [
                {"stage_key": stage, "first_day": day} for stage, day in ordered_first_seen
            ],
            "transitions": transitions,
        },
        "interventions": interventions,
        "assessment_note": (
            "Heuristic timeline indicators are provided for triage only and do not constitute "
            "definitive proof of fraud or malicious intent."
        ),
    }