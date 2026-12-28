const UPI_VPA_REGEX = /^[a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9.-]{1,64}$/;

const TRUSTED_MERCHANT_HANDLES = new Set([
    "ybl",
    "ibl",
    "axl",
    "okaxis",
    "okhdfcbank",
    "okicici",
    "oksbi",
    "paytm",
    "upi",
    "icici",
    "hdfcbank",
    "sbi",
    "kotak",
    "indus",
]);

const SUSPICIOUS_VPA_KEYWORDS = [
    "refund",
    "cashback",
    "reward",
    "prize",
    "lottery",
    "olx",
    "army",
    "customs",
    "cbi",
    "police",
    "rbi",
    "court",
    "kyc",
    "helpdesk",
    "support",
    "verify",
    "clearance",
    "escrow",
    "parcel",
];

const COLLECT_LURE_NOTE_KEYWORDS = [
    "receive",
    "refund",
    "cashback",
    "prize",
    "won",
    "winner",
    "claim",
    "reward",
    "salary",
    "bonus",
    "reversal",
    "verification",
    "pin to receive",
    "scan to get",
    "release amount",
    "olx payment",
];

const HIGH_RISK_MCC_CODES = {
    "0000": "Unverified / Personal P2P Transfer (No Merchant Category)",
    "4829": "Money Transfer / Quasi-Cash",
    "6012": "Financial Institutions — Manual Cash",
    "7995": "Betting / Gambling",
};

const KNOWN_SAFE_MCC_CODES = {
    "5411": "Grocery Stores / Supermarkets",
    "5812": "Eating Places / Restaurants",
    "5912": "Drug Stores / Pharmacies",
    "4111": "Local / Suburban Commuter Transport",
    "4900": "Utilities (Electric, Gas, Water)",
    "5311": "Department Stores",
    "5732": "Electronics Stores",
};

export const SAMPLE_UPI_PAYLOADS = [
    {
        label: "Fake OLX Refund QR (High Debit Trap)",
        payload:
            "upi://pay?pa=olx.refund.helpdesk@okicici&pn=Army%20Buyer%20Refund&am=45000&cu=INR&tn=Scan%20and%20enter%20PIN%20to%20receive%20refund",
    },
    {
        label: "Fake Cashback Collect URI",
        payload:
            "upi://collect?pa=cashback.reward99@ybl&pn=Festival%20Bonus%20Cell&am=14999&cu=INR&tn=Claim%20your%20prize%20reversal",
    },
    {
        label: "Verified Merchant Grocery QR",
        payload:
            "upi://pay?pa=dmart.pune@hdfcbank&pn=Avenue%20Supermarts&mc=5411&am=1250&cu=INR&tn=POS%20Bill%208812",
    },
];

export function inspectUpiPayloadLocally(rawUri) {
    let cleaned = String(rawUri || "").trim();
    if (!cleaned) {
        throw new Error("Paste a upi://pay URI or VPA handle to inspect.");
    }

    try {
        cleaned = decodeURIComponent(cleaned);
    } catch {
        // Preserve raw payload if percent-encoding is malformed
    }

    if (!cleaned.toLowerCase().startsWith("upi://")) {
        if (UPI_VPA_REGEX.test(cleaned)) {
            cleaned = `upi://pay?pa=${cleaned}`;
        } else {
            throw new Error(
                "Invalid UPI payload. Expected a 'upi://pay?pa=...' URI or a valid VPA handle."
            );
        }
    }

    let parsed;
    try {
        parsed = new URL(cleaned);
    } catch {
        throw new Error("Unable to parse UPI URI structure.");
    }

    const actionType = (parsed.hostname || parsed.host || "pay").toLowerCase();
    const params = {};
    for (const [k, v] of parsed.searchParams.entries()) {
        params[k.toLowerCase()] = v.trim();
    }

    const pa = params.pa || "";
    const pn = params.pn || "";
    const amRaw = params.am || "";
    const cu = (params.cu || "INR").toUpperCase();
    const tn = params.tn || "";
    const mc = params.mc || "";
    const tr = params.tr || "";
    const mode = params.mode || "";

    let amount = null;
    if (amRaw) {
        const parsedNum = Number(amRaw);
        amount = Number.isFinite(parsedNum) ? parsedNum : null;
    }

    const vpaValid = UPI_VPA_REGEX.test(pa);
    const [vpaUser, vpaHandle] = pa.includes("@") ? pa.split("@", 2) : [pa, ""];
    const vpaLower = pa.toLowerCase();
    const noteLower = `${tn} ${pn}`.toLowerCase();

    let riskScore = 0;
    const flags = [];

    if (actionType !== "pay" && actionType !== "collect") {
        riskScore += 20;
        flags.push({
            code: "NON_STANDARD_UPI_SCHEME_ACTION",
            severity: "medium",
            title: `Unusual UPI Action Path (upi://${actionType})`,
            detail:
                "Standard QR payments use upi://pay. Alternate paths may indicate a tampered payload.",
        });
    }

    if (actionType === "collect") {
        riskScore += 35;
        flags.push({
            code: "UPI_COLLECT_PULL_REQUEST",
            severity: "critical",
            title: "Debit Collect Request Detected",
            detail:
                "Approving a collect request ALWAYS debits your account; it never credits money.",
        });
    }

    if (!vpaValid) {
        riskScore += 35;
        flags.push({
            code: "MALFORMED_PAYEE_VPA",
            severity: "high",
            title: "Malformed or Missing Payee VPA (pa)",
            detail: `Payee address '${pa || "EMPTY"}' does not conform to standard user@bankhandle format.`,
        });
    } else if (!TRUSTED_MERCHANT_HANDLES.has(vpaHandle.toLowerCase())) {
        riskScore += 15;
        flags.push({
            code: "UNRECOGNIZED_PSP_HANDLE",
            severity: "medium",
            title: `Uncommon PSP Handle (@${vpaHandle})`,
            detail:
                "Handle is not among common verified Indian banking PSP suffixes; double-check payee identity.",
        });
    }

    const matchedVpaKw = [
        ...new Set(SUSPICIOUS_VPA_KEYWORDS.filter((kw) => vpaLower.includes(kw))),
    ].sort();
    if (matchedVpaKw.length > 0) {
        riskScore += 35;
        flags.push({
            code: "IMPERSONATION_VPA_KEYWORD",
            severity: "critical",
            title: "Suspicious Refund / Authority Keyword in VPA",
            detail: `Payee handle contains high-risk keywords (${matchedVpaKw.join(", ")}). Legitimate refunds do not route via personal QR codes.`,
        });
    }

    const matchedNoteLures = [
        ...new Set(
            COLLECT_LURE_NOTE_KEYWORDS.filter((kw) => noteLower.includes(kw))
        ),
    ].sort();
    if (matchedNoteLures.length > 0) {
        riskScore += 40;
        flags.push({
            code: "RECEIVE_MONEY_LURE_NOTE",
            severity: "critical",
            title: "Classic 'Enter PIN to Receive Money' Lure Detected",
            detail: `Transaction note/payee name uses credit-lure wording (${matchedNoteLures.join(", ")}). A UPI PIN is ONLY used to send money OUT of your bank account.`,
        });
    }

    const isPersonalP2p = !mc || mc === "0000";
    if (isPersonalP2p) {
        riskScore += 15;
        flags.push({
            code: "UNVERIFIED_PERSONAL_P2P_VPA",
            severity: "medium",
            title: "Unverified Personal Account (No Merchant Category Code)",
            detail:
                "Missing or 0000 merchant category code (mc). Verified businesses usually expose a 4-digit MCC (e.g., 5411, 5812).",
        });
    } else if (mc in HIGH_RISK_MCC_CODES) {
        riskScore += 20;
        flags.push({
            code: "HIGH_RISK_MCC_CATEGORY",
            severity: "high",
            title: `High-Risk Merchant Category (${mc})`,
            detail: HIGH_RISK_MCC_CODES[mc],
        });
    }

    if (amount !== null) {
        if (amount >= 25000) {
            riskScore += 30;
            flags.push({
                code: "PREFILLED_HIGH_AMOUNT",
                severity: "high",
                title: `Pre-Filled High Debit Amount (INR ${amount.toLocaleString("en-IN")})`,
                detail:
                    "QR payload locks in a high transfer amount so rushed users accidentally authorize large debits.",
            });
        } else if (amount >= 5000) {
            riskScore += 15;
            flags.push({
                code: "PREFILLED_ELEVATED_AMOUNT",
                severity: "medium",
                title: `Pre-Filled Transfer Amount (INR ${amount.toLocaleString("en-IN")})`,
                detail: "Confirm this exact amount before entering your UPI PIN.",
            });
        }

        if (isPersonalP2p && amount >= 10000) {
            riskScore += 15;
            flags.push({
                code: "HIGH_AMOUNT_TO_PERSONAL_VPA",
                severity: "high",
                title: "Large Pre-Filled Debit to Personal VPA",
                detail:
                    "Pre-filled QR codes routing large amounts to non-merchant accounts are common in marketplace/OLX scams.",
            });
        }
    }

    if (cu !== "INR") {
        riskScore += 10;
        flags.push({
            code: "NON_INR_CURRENCY_FIELD",
            severity: "low",
            title: `Unexpected Currency Code (${cu})`,
            detail: "Domestic UPI payloads should specify INR.",
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let verdict = "standard_payment_payload";
    let recommendation =
        "No common collect-lure or impersonation markers found. Remember: UPI PIN is only for sending money.";

    if (clampedScore >= 65) {
        verdict = "dangerous_debit_trap";
        recommendation =
            "DO NOT SCAN OR ENTER YOUR UPI PIN. This payload attempts to pull money from your account under a refund/reward/authority pretext. Block the sender and report on 1930.";
    } else if (clampedScore >= 35) {
        verdict = "suspicious_unverified_payload";
        recommendation =
            "High caution advised. Verify the payee's registered bank name independently before proceeding.";
    }

    const mccDescription =
        HIGH_RISK_MCC_CODES[mc] ||
        KNOWN_SAFE_MCC_CODES[mc] ||
        (isPersonalP2p ? "Unverified / Personal P2P" : `Merchant Category ${mc}`);

    return {
        raw_uri: String(rawUri).trim(),
        action_type: actionType,
        verdict,
        risk_score: clampedScore,
        recommendation,
        fields: {
            pa,
            pn: pn || "Not Provided",
            am: amount,
            cu,
            tn: tn || "None",
            mc: mc || "0000",
            mcc_description: mccDescription,
            tr: tr || null,
            mode: mode || null,
            vpa_user: vpaUser,
            vpa_handle: vpaHandle,
            is_valid_vpa: vpaValid,
            is_verified_merchant: !isPersonalP2p,
        },
        flags,
    };
}