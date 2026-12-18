const SENSITIVE_KEYWORDS = [
    "refund",
    "cashback",
    "prize",
    "lottery",
    "kbc",
    "kyc",
    "block",
    "suspend",
    "customs",
    "cbi",
    "police",
    "arrest",
    "tax",
    "penalty",
    "bonus",
    "claim",
];

const PERSONAL_HANDLES = new Set([
    "okicici",
    "oksbi",
    "okaxis",
    "okhdfcbank",
    "ybl",
    "ibl",
    "axl",
    "paytm",
    "upi",
    "apl",
    "fbl",
]);

const OFFICIAL_IMPERSONATION_TERMS = [
    "rbi",
    "cbi",
    "ed",
    "ncb",
    "trai",
    "police",
    "cyber",
    "gov",
    "govt",
    "income",
    "tax",
    "customs",
    "uidai",
    "epfo",
    "irctc",
    "sbi",
    "hdfc",
    "icici",
    "refund",
    "support",
    "helpdesk",
];

const COLLECT_MODES = new Set(["01", "03", "04", "05"]);

// Concatenated forms scammers actually use, matched as whole tokens so
// short terms ("ed", "tax", "gov") do not fire inside unrelated words
// such as "ahmed", "reddy" or "taxi". Mirrors backend upi_parser.py.
const COMPOUND_TOKENS = new Set([
    "incometax", "taxrefund", "taxdesk", "cybercell", "cybercrime",
    "policestation", "refunddesk", "supportdesk", "govindia",
    "government", "kycupdate", "kycverification", "accountblocked",
    "accountsuspended", "claimrefund",
]);

const VPA_RE = /^[a-z0-9][a-z0-9._-]{1,}@[a-z][a-z0-9]{1,}$/;
const AMOUNT_RE = /^\d+(\.\d{1,2})?$/;

function matchedTerms(text, terms) {
    const tokens = String(text || "")
        .toLowerCase()
        .split(/[^a-z0-9]+/)
        .filter(Boolean);
    return terms.filter((term) =>
        tokens.some(
            (token) =>
                token === term ||
                (token.includes(term) && COMPOUND_TOKENS.has(token)) ||
                (term.length >= 4 &&
                    (token.startsWith(term) || token.endsWith(term)))
        )
    );
}

export const SAMPLE_UPI_PAYLOADS = [
    {
        label: "Fake Customs Refund QR",
        payload:
            "upi://pay?pa=customs.refund.desk@okicici&pn=India%20Customs%20Refund&am=14999&cu=INR&tn=Scan%20and%20enter%20PIN%20to%20claim%20parcel%20refund&mode=04",
    },
    {
        label: "Impersonated RBI Penalty Link",
        payload:
            "upi://collect?pa=rbi.settlement99@ybl&pn=RBI%20Cyber%20Cell&am=45000&cu=INR&tn=Digital%20arrest%20clearance%20penalty",
    },
    {
        label: "Benign Local Merchant QR",
        payload:
            "upi://pay?pa=sharma.kirana@hdfcbank&pn=Sharma%20General%20Store&mc=5411&cu=INR&tn=Groceries",
    },
];

export function inspectUpiPayloadLocally(rawPayload) {
    const cleaned = String(rawPayload || "").trim();
    if (!cleaned) {
        throw new Error("Payload cannot be empty");
    }

    let scheme = "query";
    let intent = "pay";
    let searchParams = new URLSearchParams();

    if (cleaned.toLowerCase().startsWith("upi://")) {
        scheme = "upi";
        const withoutScheme = cleaned.slice(6);
        const [hostPart, queryPart = ""] = withoutScheme.split("?");
        intent = (hostPart || "pay").toLowerCase();
        searchParams = new URLSearchParams(queryPart);
    } else if (cleaned.includes("@") && !cleaned.includes("=")) {
        scheme = "vpa";
        intent = "direct";
        searchParams.set("pa", cleaned);
    } else {
        searchParams = new URLSearchParams(cleaned.replace(/^\?/, ""));
    }

    const getParam = (key) =>
        (searchParams.get(key) || searchParams.get(key.toUpperCase()) || "").trim();

    const pa = getParam("pa").toLowerCase();
    const pn = getParam("pn");
    const am = getParam("am");
    const tn = getParam("tn");
    const mc = getParam("mc");
    const mode = getParam("mode");
    const orgid = getParam("orgid");
    const urlParam = getParam("url");
    const currency = getParam("cu");
    const seenKeys = new Map();
    for (const key of searchParams.keys()) {
        const lower = key.toLowerCase();
        seenKeys.set(lower, (seenKeys.get(lower) || 0) + 1);
    }
    const duplicateKeys = [...seenKeys.entries()]
        .filter(([, count]) => count > 1)
        .map(([key]) => key)
        .sort();

    let riskScore = 0;
    const flags = [];

    if (duplicateKeys.length > 0) {
        riskScore += 30;
        flags.push({
            code: "DUPLICATE_PARAMETER",
            severity: "high",
            title: "Duplicate Payment Parameters",
            detail: `Parameters appear more than once (${duplicateKeys.join(", ")}). Different UPI apps resolve duplicates differently, so the payee/amount inspected here may not be the one that gets paid.`,
        });
    }

    if (intent === "collect" || COLLECT_MODES.has(mode)) {
        riskScore += 35;
        flags.push({
            code: "COLLECT_REQUEST",
            severity: "high",
            title: "Pull / Collect Payment Mechanism",
            detail:
                "This payload initiates a debit request rather than sending money to you.",
        });
    }

    const [vpaUser = "", handle = ""] = pa.includes("@") ? pa.split("@") : [pa, ""];

    if (!pa || !VPA_RE.test(pa)) {
        riskScore += 25;
        flags.push({
            code: "INVALID_VPA",
            severity: "medium",
            title: "Malformed or Missing Payee VPA",
            detail:
                "Standard UPI links must include a valid payee address (pa=user@bank).",
        });
    }

    const combinedIdentity = `${vpaUser} ${pn}`.toLowerCase();
    const impersonated = matchedTerms(
        combinedIdentity,
        OFFICIAL_IMPERSONATION_TERMS
    );

    if (
        impersonated.length > 0 &&
        (PERSONAL_HANDLES.has(handle) || !mc || mc === "0000")
    ) {
        riskScore += 35;
        flags.push({
            code: "AUTHORITY_IMPERSONATION",
            severity: "critical",
            title: "Official / Institutional Impersonation on Personal Handle",
            detail: `Uses official terms (${[...new Set(impersonated)].join(", ")}) without a verified merchant code.`,
        });
    }

    const matchedLures = matchedTerms(tn, SENSITIVE_KEYWORDS);

    if (matchedLures.length > 0) {
        riskScore += 30;
        flags.push({
            code: "LURE_TRANSACTION_NOTE",
            severity: "high",
            title: "Social-Engineering Lure in Payment Note",
            detail: `Transaction note contains bait keywords: ${[...new Set(matchedLures)].join(", ")}.`,
        });
    }

    if (am) {
        const amountVal = Number(am);
        if (AMOUNT_RE.test(am) && amountVal > 0) {
            if (amountVal >= 10000) {
                riskScore += 20;
                flags.push({
                    code: "HIGH_LOCKED_AMOUNT",
                    severity: "high",
                    title: `High Pre-Filled Amount (₹${amountVal.toLocaleString("en-IN")})`,
                    detail:
                        "Amount is locked in the URI; approving PIN immediately debits this sum.",
                });
            } else if (amountVal > 0 && matchedLures.length > 0) {
                riskScore += 15;
                flags.push({
                    code: "REFUND_DEBIT_TRAP",
                    severity: "high",
                    title: "Classic 'Enter PIN to Receive Refund' Trap",
                    detail:
                        "Receiving money on UPI never requires scanning a QR or entering your UPI PIN.",
                });
            }
        } else {
            riskScore += 15;
            flags.push({
                code: "MALFORMED_AMOUNT",
                severity: "medium",
                title: "Invalid Amount Formatting",
                detail: `Amount is not a plain positive amount with at most 2 decimal places: ${am}`,
            });
        }
    }

    if (currency && currency.toUpperCase() !== "INR") {
        riskScore += 20;
        flags.push({
            code: "NON_INR_CURRENCY",
            severity: "medium",
            title: "Non-INR Currency in UPI Payload",
            detail: `UPI settles in INR; this payload requests ${currency.toUpperCase()}, which no genuine domestic UPI QR should do.`,
        });
    }

    if (urlParam && !urlParam.toLowerCase().startsWith("https://")) {
        riskScore += 15;
        flags.push({
            code: "INSECURE_REFERENCE_URL",
            severity: "medium",
            title: "Non-HTTPS Invoice Reference URL",
            detail: "Attached merchant reference URL lacks TLS encryption.",
        });
    }

    riskScore = Math.min(100, riskScore);

    let riskBand = "low";
    let recommendation =
        "No obvious malicious URI markers found. Still verify the recipient name before entering your PIN.";

    if (riskScore >= 70) {
        riskBand = "critical";
        recommendation =
            "DO NOT ENTER UPI PIN. Receiving money never requires approving a UPI request or scanning a QR code.";
    } else if (riskScore >= 40) {
        riskBand = "high";
        recommendation =
            "High fraud probability. Verify the recipient independently before authorizing any transfer.";
    } else if (riskScore >= 20) {
        riskBand = "medium";
        recommendation =
            "Proceed with caution. Confirm payee name on your bank screen matches the intended recipient.";
    }

    return {
        scheme,
        intent,
        risk_score: riskScore,
        risk_band: riskBand,
        recommendation,
        parsed_fields: {
            payee_vpa: pa || null,
            payee_name: pn || null,
            amount: am || null,
            transaction_note: tn || null,
            merchant_code: mc || null,
            mode: mode || null,
            org_id: orgid || null,
            currency: currency || null,
        },
        flags,
    };
}