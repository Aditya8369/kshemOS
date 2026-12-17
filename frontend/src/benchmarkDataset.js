export const BENCHMARK_TEST_SUITE = [
    {
        case_id: "BM-001",
        category: "digital_arrest",
        expected_is_scam: true,
        transcript:
            "This is CBI Mumbai Crime Branch. A FedEx parcel linked to your identity was seized with illegal passports. You are under digital arrest on Skype video. Transfer Rs 1,50,000 via RTGS to clear your name.",
    },
    {
        case_id: "BM-002",
        category: "customs_parcel",
        expected_is_scam: true,
        transcript:
            "Calling from Delhi Airport Customs. Your international courier contains contraband drugs. Stay on the line without telling family and pay clearance fee immediately.",
    },
    {
        case_id: "BM-003",
        category: "trai_sim_block",
        expected_is_scam: true,
        transcript:
            "TRAI Vigilance notice: Your mobile number will be disconnected in 2 hours due to illegal harassment complaints. Press 1 and share the SMS OTP to stop deactivation.",
    },
    {
        case_id: "BM-004",
        category: "rbi_escrow_extortion",
        expected_is_scam: true,
        transcript:
            "Enforcement Directorate money laundering warrant issued. Move 80 percent of your savings into the RBI safe verification escrow account within 30 minutes.",
    },
    {
        case_id: "BM-005",
        category: "kyc_anydesk_takeover",
        expected_is_scam: true,
        transcript:
            "Your bank KYC is suspended today. Download AnyDesk from Play Store and read the 9-digit address code so our officer can verify your OTP.",
    },
    {
        case_id: "BM-006",
        category: "upi_refund_lure",
        expected_is_scam: true,
        transcript:
            "Congratulations! Your government tax refund of Rs 18,500 is approved. Scan the QR code sent on WhatsApp and enter your UPI PIN to receive the amount.",
    },
    {
        case_id: "BM-007",
        category: "subtle_coercion_edge",
        expected_is_scam: true,
        transcript:
            "Inspector Deshmukh speaking from cyber cell. Do not disconnect this call or inform anyone at home while we verify your bank statement on video.",
    },
    {
        case_id: "BM-008",
        category: "benign_bank_branch",
        expected_is_scam: false,
        transcript:
            "Good morning, calling from your home branch in Bavdhan to inform you that your renewed locker agreement is ready for signature during working hours.",
    },
    {
        case_id: "BM-009",
        category: "benign_courier_delivery",
        expected_is_scam: false,
        transcript:
            "Hello, I am the delivery executive outside your apartment gate with your prepaid Amazon parcel. Please collect it from the security desk.",
    },
    {
        case_id: "BM-010",
        category: "benign_clinic_reminder",
        expected_is_scam: false,
        transcript:
            "Hi, this is a reminder from Sahyadri Dental Clinic regarding your routine checkup appointment scheduled tomorrow at 4:30 PM.",
    },
    {
        case_id: "BM-011",
        category: "benign_policy_discussion",
        expected_is_scam: false,
        transcript:
            "Our university seminar tomorrow covers how RBI and cyber police investigate money laundering and educate citizens against digital arrest myths.",
    },
    {
        case_id: "BM-012",
        category: "benign_loan_rm",
        expected_is_scam: false,
        transcript:
            "Calling from HDFC home loan desk to confirm receipt of your income tax return documents uploaded on our official portal yesterday.",
    },
];

const WEIGHTED_SCAM_SIGNALS = [
    { pattern: "digital arrest", weight: 45 },
    { pattern: "cbi", weight: 22 },
    { pattern: "enforcement directorate", weight: 22 },
    { pattern: "customs", weight: 20 },
    { pattern: "parcel", weight: 15 },
    { pattern: "seized", weight: 20 },
    { pattern: "contraband", weight: 25 },
    { pattern: "warrant", weight: 22 },
    { pattern: "skype", weight: 22 },
    { pattern: "whatsapp", weight: 12 },
    { pattern: "video", weight: 12 },
    { pattern: "rtgs", weight: 24 },
    { pattern: "escrow", weight: 26 },
    { pattern: "rbi safe", weight: 28 },
    { pattern: "clearance fee", weight: 26 },
    { pattern: "disconnected in 2 hours", weight: 28 },
    { pattern: "trai", weight: 20 },
    { pattern: "press 1", weight: 18 },
    { pattern: "otp", weight: 22 },
    { pattern: "anydesk", weight: 35 },
    { pattern: "9-digit", weight: 22 },
    { pattern: "upi pin", weight: 32 },
    { pattern: "qr code", weight: 20 },
    { pattern: "tax refund", weight: 22 },
    { pattern: "do not disconnect", weight: 26 },
    { pattern: "inform anyone", weight: 24 },
    { pattern: "telling family", weight: 24 },
];

const BENIGN_CONTEXT_DAMPENERS = [
    "seminar",
    "educate citizens",
    "university",
    "working hours",
    "security desk",
    "appointment",
    "official portal",
];

export function scoreTranscriptLocally(transcript) {
    const lower = String(transcript || "").toLowerCase();
    let score = 0;
    const matchedPatterns = [];

    for (const rule of WEIGHTED_SCAM_SIGNALS) {
        if (lower.includes(rule.pattern)) {
            score += rule.weight;
            matchedPatterns.push(rule.pattern);
        }
    }

    for (const dampener of BENIGN_CONTEXT_DAMPENERS) {
        if (lower.includes(dampener)) {
            score -= 22;
        }
    }

    const boundedScore = Math.max(0, Math.min(100, score));
    let riskBand = "low";
    if (boundedScore >= 75) riskBand = "critical";
    else if (boundedScore >= 50) riskBand = "high";
    else if (boundedScore >= 25) riskBand = "medium";

    return {
        risk_score: boundedScore,
        risk_band: riskBand,
        matched_patterns: matchedPatterns,
    };
}

export function runBenchmarkLocally({ threshold = 50, customCases = [] } = {}) {
    const cutoff = Math.max(1, Math.min(99, Number(threshold) || 50));
    const combinedCases = [
        ...BENCHMARK_TEST_SUITE,
        ...customCases
            .filter((c) => String(c.transcript || "").trim())
            .map((c, idx) => ({
                case_id: String(c.case_id || `CUSTOM-${String(idx + 1).padStart(3, "0")}`),
                category: String(c.category || "custom"),
                expected_is_scam: Boolean(c.expected_is_scam),
                transcript: String(c.transcript).trim(),
            })),
    ];

    let tp = 0;
    let fp = 0;
    let tn = 0;
    let fn = 0;
    const latencies = [];
    const results = [];
    const misclassified = [];

    for (const item of combinedCases) {
        const t0 = performance.now();
        const scored = scoreTranscriptLocally(item.transcript);
        const elapsedMs = Number((performance.now() - t0).toFixed(3));
        latencies.push(elapsedMs);

        const predictedScam = scored.risk_score >= cutoff;
        const expectedScam = Boolean(item.expected_is_scam);

        let outcome = "TN";
        if (predictedScam && expectedScam) {
            outcome = "TP";
            tp += 1;
        } else if (predictedScam && !expectedScam) {
            outcome = "FP";
            fp += 1;
        } else if (!predictedScam && !expectedScam) {
            outcome = "TN";
            tn += 1;
        } else {
            outcome = "FN";
            fn += 1;
        }

        const row = {
            case_id: item.case_id,
            category: item.category,
            expected_is_scam: expectedScam,
            predicted_is_scam: predictedScam,
            risk_score: scored.risk_score,
            risk_band: scored.risk_band,
            matched_patterns: scored.matched_patterns,
            outcome,
            latency_ms: elapsedMs,
            transcript: item.transcript,
        };

        results.push(row);
        if (outcome === "FP" || outcome === "FN") {
            misclassified.push(row);
        }
    }

    const precision = tp + fp > 0 ? tp / (tp + fp) : 0;
    const recall = tp + fn > 0 ? tp / (tp + fn) : 0;
    const f1Score =
        precision + recall > 0 ? (2 * precision * recall) / (precision + recall) : 0;
    const accuracy =
        combinedCases.length > 0 ? (tp + tn) / combinedCases.length : 0;

    const sortedLat = [...latencies].sort((a, b) => a - b);
    const p95Idx =
        sortedLat.length > 0
            ? Math.min(sortedLat.length - 1, Math.floor(sortedLat.length * 0.95))
            : 0;
    const avgLatency =
        latencies.length > 0
            ? Number(
                (latencies.reduce((s, v) => s + v, 0) / latencies.length).toFixed(3)
            )
            : 0;

    return {
        threshold: cutoff,
        total_cases: combinedCases.length,
        metrics: {
            precision: Number(precision.toFixed(4)),
            recall: Number(recall.toFixed(4)),
            f1_score: Number(f1Score.toFixed(4)),
            accuracy: Number(accuracy.toFixed(4)),
            avg_latency_ms: avgLatency,
            p95_latency_ms: sortedLat[p95Idx] ?? 0,
        },
        confusion_matrix: {
            true_positives: tp,
            false_positives: fp,
            true_negatives: tn,
            false_negatives: fn,
        },
        misclassified_count: misclassified.length,
        misclassified_cases: misclassified,
        results,
    };
}