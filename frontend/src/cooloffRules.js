const COERCION_TRIGGER_KEYWORDS = [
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
];

export const REFLECTION_PROMPTS = [
    "Did someone on an active phone or video call instruct you to make this transfer urgently?",
    "Are you sending money to a 'government', 'RBI', 'police', or 'court verification' account?",
    "Were you told to keep this payment secret from your family or bank staff?",
    "Have you independently verified the recipient via an official phone number you looked up yourself?",
];

export function evaluateTransferCoolOffLocally({
    amountInr,
    beneficiaryName = "",
    beneficiaryVpaOrAccount = "",
    isFirstTimeBeneficiary = true,
    onActiveCall = false,
    instructedUrgency = false,
    askedForSecrecy = false,
    liquidatingSavingsOrFd = false,
    transferReason = "",
}) {
    const cleanAmount = Math.max(0, Number(amountInr) || 0);
    const combined = `${transferReason} ${beneficiaryName} ${beneficiaryVpaOrAccount}`.toLowerCase();

    let riskScore = 0;
    const riskFactors = [];

    if (cleanAmount >= 100000) {
        riskScore += 30;
        riskFactors.push({
            code: "HIGH_VALUE_TRANSFER",
            severity: "high",
            title: `High-Value Outflow (INR ${cleanAmount.toLocaleString("en-IN")})`,
            detail:
                "Transfers at or above INR 1,00,000 carry heightened irreversible loss risk on instant rails.",
        });
    } else if (cleanAmount >= 25000) {
        riskScore += 15;
        riskFactors.push({
            code: "ELEVATED_TRANSFER_AMOUNT",
            severity: "medium",
            title: `Elevated Transfer Amount (INR ${cleanAmount.toLocaleString("en-IN")})`,
            detail:
                "Substantial single-transaction transfer warranting recipient confirmation.",
        });
    }

    if (isFirstTimeBeneficiary) {
        riskScore += 20;
        riskFactors.push({
            code: "FIRST_TIME_BENEFICIARY",
            severity: "medium",
            title: "Unverified First-Time Beneficiary",
            detail:
                "No prior settled transaction history exists with this account or VPA.",
        });
    }

    if (onActiveCall) {
        riskScore += 30;
        riskFactors.push({
            code: "ACTIVE_CALL_DURING_TRANSFER",
            severity: "critical",
            title: "Initiated While on an Active Voice / Video Call",
            detail:
                "Live coaching during payment execution is the primary hallmark of digital arrest and tech-support scams.",
        });
    }

    if (instructedUrgency) {
        riskScore += 25;
        riskFactors.push({
            code: "ARTIFICIAL_TIME_PRESSURE",
            severity: "high",
            title: "Artificial Deadline / Panic Pressure",
            detail:
                "Scammers manufacture countdowns to stop you from consulting family or bank officers.",
        });
    }

    if (askedForSecrecy) {
        riskScore += 30;
        riskFactors.push({
            code: "ISOLATION_SECRECY_DIRECTIVE",
            severity: "critical",
            title: "Instructed Not to Inform Family or Bank",
            detail:
                "Legitimate institutions never forbid you from speaking with relatives or branch staff.",
        });
    }

    if (liquidatingSavingsOrFd) {
        riskScore += 25;
        riskFactors.push({
            code: "EMERGENCY_SAVINGS_LIQUIDATION",
            severity: "high",
            title: "Sudden FD / Savings Liquidation",
            detail:
                "Breaking long-term deposits for an unscheduled transfer strongly indicates external coercion.",
        });
    }

    const matchedKeywords = [
        ...new Set(
            COERCION_TRIGGER_KEYWORDS.filter((kw) => combined.includes(kw))
        ),
    ].sort();

    if (matchedKeywords.length > 0) {
        riskScore += Math.min(35, matchedKeywords.length * 12);
        riskFactors.push({
            code: "COERCIVE_PURPOSE_KEYWORDS",
            severity: "critical",
            title: "Scam Script Keywords in Transfer Purpose",
            detail: `Detected high-risk terms: ${matchedKeywords.join(", ")}.`,
        });
    }

    const clampedScore = Math.min(100, riskScore);
    const enforceCooloff = clampedScore >= 45;
    const cooloffDurationSeconds = enforceCooloff ? 300 : 0;

    let riskBand = "low";
    let advisory =
        "Standard transfer profile. Proceed only if you personally know the recipient.";

    if (clampedScore >= 70) {
        riskBand = "critical";
        advisory =
            "MANDATORY 5-MINUTE COOL-OFF & GUARDIAN CHECK. Hang up any active call before proceeding.";
    } else if (enforceCooloff) {
        riskBand = "high";
        advisory =
            "5-MINUTE REFLECTION PAUSE TRIGGERED. Confirm recipient identity with a trusted family guardian.";
    } else if (clampedScore >= 20) {
        riskBand = "medium";
        advisory =
            "Verify the beneficiary name displayed by your bank before authorizing your PIN/OTP.";
    }

    return {
        session_id: `CLF-${Math.random().toString(16).slice(2, 8).toUpperCase()}`,
        created_at: new Date().toISOString(),
        amount_inr: Number(cleanAmount.toFixed(2)),
        beneficiary_name:
            String(beneficiaryName || "Unspecified Recipient").trim(),
        beneficiary_vpa_or_account: String(beneficiaryVpaOrAccount || "").trim(),
        risk_score: clampedScore,
        risk_band: riskBand,
        enforce_cooloff: enforceCooloff,
        cooloff_duration_seconds: cooloffDurationSeconds,
        advisory,
        risk_factors: riskFactors,
        reflection_prompts: REFLECTION_PROMPTS,
        guardian_check_status: enforceCooloff ? "pending" : "not_required",
        guardian_contact: null,
        decision: enforceCooloff ? "held_for_reflection" : "cleared",
    };
}

export function formatCountdownClock(secondsRemaining) {
    const safeSec = Math.max(0, Math.floor(secondsRemaining));
    const mins = Math.floor(safeSec / 60);
    const secs = safeSec % 60;
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}