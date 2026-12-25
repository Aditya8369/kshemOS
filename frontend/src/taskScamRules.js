const TELEGRAM_HANDLE_REGEX = /@[a-zA-Z0-9_]{4,32}/g;
const DAILY_ROI_REGEX =
    /\b(?:earn|make|profit|return|income)\s*(?:rs\.?|inr|₹)?\s*(\d{3,6})\s*(?:\/|per)?\s*(?:day|daily|hr|hour)\b/gi;
const PERCENT_RETURN_REGEX =
    /\b(\d{2,3})\s*%\s*(?:daily|per day|profit|commission|bonus|return)\b/gi;

const CLONED_BRAND_LURES = [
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
];

const STAGE_1_LURE_KEYWORDS = [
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
];

const STAGE_2_PLATFORM_PIVOT_KEYWORDS = [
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
];

const STAGE_3_PREPAID_RECHARGE_KEYWORDS = [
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
];

const STAGE_4_WITHDRAWAL_LOCK_KEYWORDS = [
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
];

export const SAMPLE_TASK_SCAMS = [
    {
        label: "Stage 4: Frozen Balance Recharge Trap",
        message_text:
            "Your Booking.com VIP task hit a combination order and your wallet has negative balance. Account frozen! Contact receptionist @Booking_HR_Desk_Bot on Telegram and recharge Rs 48,000 immediately to unlock funds with 30% commission.",
        telegram_handle: "@Booking_HR_Desk_Bot",
        claimed_brand: "Booking.com",
        promised_daily_inr: 8000,
        already_paid_inr: 15000,
        next_deposit_asked_inr: 48000,
    },
    {
        label: "Stage 1: YouTube Like Work-From-Home Lure",
        message_text:
            "Part-time job! Just like YouTube videos and earn Rs 5000 daily from home. No experience needed. Join our Telegram work group and send salary code to HR manager @YT_Payout_Helper.",
        telegram_handle: "@YT_Payout_Helper",
        claimed_brand: "YouTube",
        promised_daily_inr: 5000,
        already_paid_inr: 0,
        next_deposit_asked_inr: 0,
    },
    {
        label: "Standard Corporate Careers Outreach",
        message_text:
            "Hi, thank you for applying via our official portal. We would like to schedule a 30-minute technical interview next Tuesday via Google Meet.",
        telegram_handle: "",
        claimed_brand: "",
        promised_daily_inr: 0,
        already_paid_inr: 0,
        next_deposit_asked_inr: 0,
    },
];

export function analyzeTaskScamLocally({
    messageText = "",
    telegramHandle = "",
    claimedBrand = "",
    promisedDailyInr = 0,
    alreadyPaidInr = 0,
    nextDepositAskedInr = 0,
}) {
    const rawText = String(messageText || "").trim();
    const explicitHandle = String(telegramHandle || "").trim();
    const depositAsked = Number(nextDepositAskedInr) || 0;

    if (!rawText && !explicitHandle && depositAsked <= 0) {
        throw new Error(
            "Provide a job-offer message, Telegram handle, or task recharge details."
        );
    }

    const lowerCorpus = `${rawText} ${explicitHandle} ${claimedBrand}`.toLowerCase();
    const handleSet = new Set(rawText.match(TELEGRAM_HANDLE_REGEX) || []);
    if (explicitHandle) {
        handleSet.add(
            explicitHandle.startsWith("@") ? explicitHandle : `@${explicitHandle}`
        );
    }
    const handles = [...handleSet].sort();

    let riskScore = 0;
    const flags = [];
    const detectedStages = [];

    const s1Hits = [...new Set(STAGE_1_LURE_KEYWORDS.filter((kw) => lowerCorpus.includes(kw)))];
    const s2Hits = [...new Set(STAGE_2_PLATFORM_PIVOT_KEYWORDS.filter((kw) => lowerCorpus.includes(kw)))];
    const s3Hits = [...new Set(STAGE_3_PREPAID_RECHARGE_KEYWORDS.filter((kw) => lowerCorpus.includes(kw)))];
    const s4Hits = [...new Set(STAGE_4_WITHDRAWAL_LOCK_KEYWORDS.filter((kw) => lowerCorpus.includes(kw)))];

    if (s1Hits.length > 0) {
        detectedStages.push("stage_1_initial_lure");
        riskScore += Math.min(25, 12 + s1Hits.length * 4);
        flags.push({
            code: "STAGE_1_MICRO_TASK_LURE",
            severity: "medium",
            title: "Stage 1: Low-Effort Micro-Task Job Lure",
            detail: `Matched initial recruitment bait: ${s1Hits.sort().join(", ")}.`,
        });
    }

    if (s2Hits.length > 0 || handles.length > 0) {
        detectedStages.push("stage_2_telegram_pivot");
        riskScore += 20;
        const hasBotHandle = handles.some((h) =>
            /bot|hr|desk|pay/i.test(h)
        );
        flags.push({
            code: "STAGE_2_OFF_PLATFORM_PIVOT",
            severity: hasBotHandle ? "high" : "medium",
            title: "Stage 2: Telegram / 'Receptionist' Funnel Pivot",
            detail: `Redirects victims off WhatsApp/SMS to Telegram handlers (${handles.join(", ") || "group/bot"}).`,
        });
    }

    if (s3Hits.length > 0 || depositAsked > 0) {
        detectedStages.push("stage_3_prepaid_recharge");
        riskScore += 35;
        flags.push({
            code: "STAGE_3_ADVANCE_FEE_RECHARGE",
            severity: "critical",
            title: "Stage 3: Prepaid 'VIP / Merchant Task' Deposit Trap",
            detail:
                "Legitimate employers NEVER require employees to recharge balances or pay advance deposits to unlock tasks.",
        });
    }

    if (s4Hits.length > 0) {
        detectedStages.push("stage_4_withdrawal_extortion");
        riskScore += 40;
        flags.push({
            code: "STAGE_4_WITHDRAWAL_LOCK_EXTORTION",
            severity: "critical",
            title: "Stage 4: Frozen Balance / 'Combination Order' Sunk-Cost Trap",
            detail: `Detected exit-blocking extortion cues: ${s4Hits.sort().join(", ")}.`,
        });
    }

    const clonedBrands = [
        ...new Set(CLONED_BRAND_LURES.filter((b) => lowerCorpus.includes(b))),
    ].sort();

    if (clonedBrands.length > 0 && (s1Hits.length > 0 || s2Hits.length > 0 || s3Hits.length > 0)) {
        riskScore += 18;
        flags.push({
            code: "CLONED_BRAND_IMPERSONATION",
            severity: "high",
            title: `Cloned Brand Lure (${clonedBrands.join(", ")})`,
            detail:
                "Scammers falsely impersonate major e-commerce/travel platforms to legitimize fake rating tasks.",
        });
    }

    let impliedDaily = Number(promisedDailyInr) || 0;
    for (const m of rawText.matchAll(DAILY_ROI_REGEX)) {
        impliedDaily = Math.max(impliedDaily, Number(m[1]) || 0);
    }
    const pctValues = [...rawText.matchAll(PERCENT_RETURN_REGEX)].map((m) =>
        Number(m[1]) || 0
    );
    const maxPct = pctValues.length > 0 ? Math.max(...pctValues) : 0;

    if (impliedDaily >= 2000 || maxPct >= 15) {
        riskScore += 25;
        flags.push({
            code: "IMPOSSIBLE_DAILY_ROI",
            severity: "high",
            title: "Unrealistic Daily Return / Commission Promise",
            detail: `${impliedDaily >= 2000
                    ? `Promises INR ${impliedDaily.toLocaleString("en-IN")}/day`
                    : `Promises ${maxPct}% daily return/commission`
                } for trivial clicks or ratings.`,
        });
    }

    const paidSoFar = Number(alreadyPaidInr) || 0;
    if (paidSoFar > 0 && depositAsked > paidSoFar) {
        riskScore += 20;
        flags.push({
            code: "ESCALATING_DEPOSIT_MULTIPLIER",
            severity: "critical",
            title: "Escalating Advance-Fee Multiplier Detected",
            detail: `Next deposit (INR ${depositAsked.toLocaleString(
                "en-IN"
            )}) exceeds prior paid amount (INR ${paidSoFar.toLocaleString(
                "en-IN"
            )}), matching sunk-cost task escalation.`,
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let verdict = "low_risk_unverified_offer";
    let currentStage = detectedStages[detectedStages.length - 1] || "none";
    let recommendation =
        "No overt prepaid recharge trap detected. Still verify job offers strictly on the company's official careers domain.";

    if (clampedScore >= 70) {
        verdict = "confirmed_task_scam_funnel";
        currentStage =
            detectedStages[detectedStages.length - 1] || "stage_3_prepaid_recharge";
        recommendation =
            "STOP IMMEDIATELY. Do NOT recharge another rupee to 'unlock' prior deposits. Export chat screenshots, preserve UTRs, and report on 1930 / cybercrime.gov.in.";
    } else if (clampedScore >= 40) {
        verdict = "high_risk_job_lure";
        currentStage =
            detectedStages[detectedStages.length - 1] || "stage_2_telegram_pivot";
        recommendation =
            "Strong indicators of a prepaid Telegram task scam. Exit the group, block all receptionist handles, and never pay to work.";
    }

    return {
        risk_score: clampedScore,
        verdict,
        current_funnel_stage: currentStage,
        detected_stages: detectedStages,
        extracted_handles: handles,
        cloned_brands: clonedBrands,
        implied_daily_inr: impliedDaily,
        recommendation,
        flags,
    };
}