export const GROOMING_STAGE_DEFINITIONS = [
    {
        stage_key: "stage_1_love_bombing_pivot",
        order: 1,
        label: "Stage 1: Love-Bombing & Off-Platform Pivot",
        weight: 18,
        keywords: [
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
        explanation:
            "Scammer builds rapid emotional rapport and quickly migrates conversation from dating/social apps to encrypted WhatsApp or Telegram.",
    },
    {
        stage_key: "stage_2_wealth_flexing",
        order: 2,
        label: "Stage 2: Lifestyle Flexing & Insider Trading Hook",
        weight: 22,
        keywords: [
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
        explanation:
            "Introduces fabricated screenshots of effortless crypto/forex wealth and offers to 'mentor' the victim using a private insider strategy.",
    },
    {
        stage_key: "stage_3_simulated_withdrawal",
        order: 3,
        label: "Stage 3: Bait Deposit & Simulated Small Withdrawal",
        weight: 26,
        keywords: [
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
        explanation:
            "Uses a cloned trading dashboard to display fake gains and allows one small 'test withdrawal' to convince the victim to liquidate savings.",
    },
    {
        stage_key: "stage_4_frozen_tax_extortion",
        order: 4,
        label: "Stage 4: Frozen Account, Tax & Verification Fee Demand",
        weight: 34,
        keywords: [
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
        explanation:
            "Blocks withdrawal of fabricated profits and demands escalating upfront 'taxes', 'AML fees', or 'verification deposits' until funds are exhausted.",
    },
];

export const SAMPLE_GROOMING_TIMELINE = [
    {
        day: 1,
        sender: "Contact",
        message:
            "Oh sorry, wrong number! You seem so kind though, it feels like destiny. Let's move to WhatsApp so I can delete the app.",
    },
    {
        day: 5,
        sender: "Contact",
        message:
            "Just got off a call with my uncle in Singapore who is a financial analyst. He gave me an insider signal for gold futures on MT5 with 20% profit.",
    },
    {
        day: 11,
        sender: "Contact",
        message:
            "Start with small—just 100 USDT and try a test withdrawal. You saw profit immediately! Now let's add more capital for the VIP pool.",
    },
    {
        day: 19,
        sender: "Contact",
        message:
            "Support said your withdrawal frozen due to anti-money laundering review. You must pay tax first—20% tax and a security deposit to withdraw.",
    },
];

export function analyzeGroomingTimelineLocally({
    conversationEntries = [],
    rawTranscript = "",
    daysElapsed = 0,
    totalDepositedInr = 0,
}) {
    const entries = [];
    if (conversationEntries && conversationEntries.length > 0) {
        conversationEntries.forEach((item, idx) => {
            const msg = String(item.message || "").trim();
            if (!msg) return;
            entries.push({
                day: Number(item.day) || idx + 1,
                sender: String(item.sender || "Contact").trim(),
                message: msg,
            });
        });
    } else if (String(rawTranscript || "").trim()) {
        String(rawTranscript)
            .split(/\r?\n/)
            .forEach((line, idx) => {
                const cleaned = line.trim();
                if (cleaned) {
                    entries.push({
                        day: idx + 1,
                        sender: `Log #${idx + 1}`,
                        message: cleaned,
                    });
                }
            });
    }

    if (entries.length === 0) {
        throw new Error(
            "Add at least one conversation entry or paste a chat transcript."
        );
    }

    const stageHits = {};
    for (const s of GROOMING_STAGE_DEFINITIONS) {
        stageHits[s.stage_key] = new Set();
    }

    let cumulativeScore = 0;
    const timeline = entries.map((entry) => {
        const lower = entry.message.toLowerCase();
        const matchedInEntry = new Set();

        for (const stage of GROOMING_STAGE_DEFINITIONS) {
            const hits = stage.keywords.filter((kw) => lower.includes(kw));
            if (hits.length > 0) {
                hits.forEach((h) => stageHits[stage.stage_key].add(h));
                matchedInEntry.add(stage.stage_key);
            }
        }

        let delta = 0;
        for (const key of matchedInEntry) {
            const def = GROOMING_STAGE_DEFINITIONS.find((s) => s.stage_key === key);
            if (def && (entry.day <= 7 || def.order >= 3)) {
                delta += Math.floor(def.weight * 0.45);
            }
        }
        cumulativeScore = Math.min(100, cumulativeScore + delta);

        return {
            ...entry,
            triggered_stages: [...matchedInEntry].sort(),
            cumulative_risk: cumulativeScore,
        };
    });

    const detectedStages = [];
    let baseStageScore = 0;
    for (const stage of GROOMING_STAGE_DEFINITIONS) {
        const hits = [...stageHits[stage.stage_key]].sort();
        if (hits.length > 0) {
            baseStageScore += stage.weight;
            detectedStages.push({
                stage_key: stage.stage_key,
                order: stage.order,
                label: stage.label,
                weight: stage.weight,
                matched_keywords: hits,
                explanation: stage.explanation,
            });
        }
    }

    let escalationBonus = 0;
    if (detectedStages.length >= 3) escalationBonus += 15;
    if (
        Number(totalDepositedInr) >= 50000 &&
        stageHits.stage_4_frozen_tax_extortion.size > 0
    ) {
        escalationBonus += 12;
    }

    const finalScore = Math.min(
        100,
        Math.max(baseStageScore + escalationBonus, cumulativeScore)
    );
    const highestStage =
        detectedStages.length > 0
            ? detectedStages[detectedStages.length - 1].stage_key
            : "none";

    let verdict = "low_grooming_risk";
    let recommendation =
        "No structured pig-butchering progression detected in the submitted timeline.";

    if (finalScore >= 70) {
        verdict = "active_pig_butchering_grooming";
        recommendation =
            "CRITICAL PIG-BUTCHERING ESCALATION DETECTED. Do NOT deposit any 'tax', 'AML', or 'unlock' fee—the displayed profits on the app are completely fabricated. Cease contact, preserve chat logs/wallet hashes, and report on 1930 / cybercrime.gov.in.";
    } else if (finalScore >= 40) {
        verdict = "high_risk_investment_grooming";
        recommendation =
            "Multiple romance/crypto grooming stages matched. Never install MT5/third-party APK trading apps or move funds based on an online acquaintance's insider tips.";
    } else if (finalScore >= 20) {
        verdict = "early_pivot_warning";
        recommendation =
            "Early off-platform pivot or wealth-flexing cues detected. Refuse financial advice from online-only contacts.";
    }

    const maxDay = Math.max(...entries.map((e) => e.day), 1);

    return {
        escalation_risk_score: finalScore,
        verdict,
        highest_stage_reached: highestStage,
        stages_detected_count: detectedStages.length,
        days_span: Math.max(Number(daysElapsed) || 0, maxDay),
        total_deposited_inr: Math.max(0, Number(totalDepositedInr) || 0),
        recommendation,
        detected_stages: detectedStages,
        timeline,
    };
}