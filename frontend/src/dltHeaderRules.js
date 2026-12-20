const DLT_HEADER_REGEX = /^([A-Z]{2})-([A-Z0-9]{6})(?:-([SPTG]))?$/i;

export const OPERATOR_CIRCLE_CODES = {
    VM: "Vodafone Idea (Maharashtra)",
    VD: "Vodafone Idea (Delhi)",
    VK: "Vodafone Idea (Kolkata)",
    AD: "Airtel (Delhi)",
    AM: "Airtel (Mumbai)",
    AX: "Airtel (Pan-India)",
    JD: "Jio (Delhi)",
    JM: "Jio (Mumbai)",
    JX: "Jio (Pan-India)",
    BP: "BSNL (Punjab)",
    BM: "BSNL (Maharashtra)",
    TM: "Tata Teleservices (Mumbai)",
};

export const DLT_CATEGORY_TAGS = {
    S: "Service (Implicit/Explicit)",
    T: "Transactional (OTP / Banking)",
    G: "Government",
    P: "Promotional",
};

export const VERIFIED_SENDER_IDS = {
    SBIBNK: { entity: "State Bank of India", category: "banking" },
    SBIINB: { entity: "State Bank of India (NetBanking)", category: "banking" },
    SBIUPI: { entity: "State Bank of India (UPI)", category: "banking" },
    HDFCBK: { entity: "HDFC Bank", category: "banking" },
    ICICIB: { entity: "ICICI Bank", category: "banking" },
    AXISBK: { entity: "Axis Bank", category: "banking" },
    KOTAKB: { entity: "Kotak Mahindra Bank", category: "banking" },
    PNBSMS: { entity: "Punjab National Bank", category: "banking" },
    BOBTXN: { entity: "Bank of Baroda", category: "banking" },
    CANBNK: { entity: "Canara Bank", category: "banking" },
    RBISAY: { entity: "Reserve Bank of India", category: "regulator" },
    UIDAIK: { entity: "UIDAI (Aadhaar)", category: "government" },
    EPFOHO: { entity: "Employees' Provident Fund Organisation", category: "government" },
    ITDCPC: { entity: "Income Tax Department", category: "government" },
    VAAHAN: { entity: "MoRTH / Parivahan", category: "government" },
    I4CMHA: { entity: "Indian Cyber Crime Coordination Centre (I4C)", category: "government" },
    CYBERP: { entity: "Cyber Crime Helpline 1930", category: "government" },
};

const HIGH_RISK_ISD_PREFIXES = {
    "+92": "Pakistan (+92) — high-frequency impersonation gateway for fake CBI/Customs calls",
    "+44": "United Kingdom (+44) — virtual VoIP DID commonly rented for digital arrest calls",
    "+1": "North America (+1) — virtual VoIP trunk frequently spoofed as Indian officials",
    "+855": "Cambodia (+855) — documented cyber-scam compound origin",
    "+95": "Myanmar (+95) — documented cyber-scam compound origin",
    "+856": "Laos (+856) — documented cyber-scam compound origin",
    "+971": "UAE (+971) — international gateway used in courier/customs lures",
    "+60": "Malaysia (+60) — international VoIP relay prefix",
};

export const SAMPLE_TELECOM_CHECKS = [
    {
        label: "Spoofed DLT Header + +92 CBI Call",
        sms_header: "VM-SB1BNK-T",
        caller_number: "+92-300-8841920",
        claimed_entity: "State Bank of India / CBI Cyber Wing",
    },
    {
        label: "10-Digit Mobile Fake TRAI Notice",
        sms_header: "+919820441190",
        caller_number: "+44 7700 900412",
        claimed_entity: "TRAI Vigilance Department",
    },
    {
        label: "Official SBI DLT Header & 160-Series",
        sms_header: "VM-SBIBNK-T",
        caller_number: "1600123456",
        claimed_entity: "State Bank of India",
    },
];

function normalizeHomoglyphs(code) {
    const map = { 0: "O", 1: "I", 3: "E", 4: "A", 5: "S", 7: "T", 8: "B" };
    return code.replace(/[0134578]/g, (ch) => map[ch] || ch);
}

function inspectDltHeaderLocally(senderId, claimedEntity = "") {
    const raw = String(senderId || "").trim().toUpperCase();
    if (!raw) {
        return {
            provided: false,
            is_valid_dlt_syntax: false,
            risk_score: 0,
            flags: [],
        };
    }

    const flags = [];
    let score = 0;

    if (/^(?:\+91|91)?[6-9]\d{9}$/.test(raw.replace(/[\s-]/g, ""))) {
        score += 45;
        flags.push({
            code: "PERSONAL_10DIGIT_MOBILE_SENDER",
            severity: "critical",
            title: "10-Digit Personal Mobile Number Used as Institutional SMS Sender",
            detail: `Sender '${raw}' is a personal mobile number. Banks and government agencies use registered 6-character TRAI DLT headers.`,
        });
        return {
            provided: true,
            raw_header: raw,
            is_valid_dlt_syntax: false,
            operator_circle: null,
            sender_code: null,
            service_suffix: null,
            verified_entity: null,
            risk_score: score,
            flags,
        };
    }

    const match = raw.match(DLT_HEADER_REGEX);
    let prefix = "";
    let senderCode = "";
    let suffix = null;

    if (!match) {
        score += 35;
        flags.push({
            code: "NON_CONFORMING_DLT_HEADER",
            severity: "high",
            title: "Invalid TRAI DLT Header Structure",
            detail: `Header '${raw}' does not match standard XX-YYYYYY or XX-YYYYYY-T/S/G/P format.`,
        });
        senderCode = raw.replace(/[^A-Z0-9]/g, "").slice(-6);
    } else {
        [, prefix, senderCode, suffix = null] = match;
        if (!(prefix in OPERATOR_CIRCLE_CODES)) {
            score += 15;
            flags.push({
                code: "UNRECOGNIZED_OPERATOR_CIRCLE",
                severity: "medium",
                title: `Uncommon Operator/Circle Prefix (${prefix})`,
                detail: `Prefix '${prefix}' is not in standard Indian telecom circle mappings.`,
            });
        }
    }

    const verified = VERIFIED_SENDER_IDS[senderCode] || null;
    const normalizedCode = normalizeHomoglyphs(senderCode);

    if (verified) {
        if (suffix === "P") {
            score += 25;
            flags.push({
                code: "PROMOTIONAL_SUFFIX_ON_TRANSACTIONAL_ENTITY",
                severity: "medium",
                title: "Promotional (-P) Suffix on Institutional Header",
                detail:
                    "Transactional OTPs and security notices must carry -T or -S, not -P.",
            });
        }
    } else {
        let spoofTarget = null;
        for (const [knownCode, meta] of Object.entries(VERIFIED_SENDER_IDS)) {
            if (normalizedCode === knownCode) {
                spoofTarget = [knownCode, meta.entity];
                break;
            }
            if (
                ["SBI", "HDFC", "ICIC", "AXIS", "RBI", "CBI", "UIDA", "EPFO", "TRAI"].some(
                    (tok) => normalizedCode.includes(tok)
                )
            ) {
                spoofTarget = [knownCode, meta.entity];
                break;
            }
        }

        if (spoofTarget) {
            score += 45;
            flags.push({
                code: "HOMOGLYPH_DLT_SENDER_SPOOF",
                severity: "critical",
                title: `Spoofed / Lookalike DLT Sender Code (${senderCode})`,
                detail: `Sender code '${senderCode}' mimics official institutional IDs (e.g., ${spoofTarget[0]} — ${spoofTarget[1]}).`,
            });
        } else if (claimedEntity.trim()) {
            score += 25;
            flags.push({
                code: "UNREGISTERED_SENDER_FOR_CLAIMED_ORG",
                severity: "high",
                title: "Unrecognized Sender ID for Claimed Institution",
                detail: `Sender '${senderCode}' is not mapped to '${claimedEntity.trim()}' in the institutional registry.`,
            });
        }
    }

    return {
        provided: true,
        raw_header: raw,
        is_valid_dlt_syntax: Boolean(match),
        operator_circle: OPERATOR_CIRCLE_CODES[prefix] || prefix || null,
        sender_code: senderCode,
        service_suffix: suffix ? DLT_CATEGORY_TAGS[suffix] || suffix : null,
        verified_entity: verified ? verified.entity : null,
        risk_score: Math.min(100, score),
        flags,
    };
}

function inspectCallerNumberLocally(callerNumber, claimedEntity = "") {
    const raw = String(callerNumber || "").trim();
    if (!raw) {
        return { provided: false, risk_score: 0, flags: [] };
    }

    let compact = raw.replace(/[\s\-().]/g, "");
    if (compact.startsWith("00")) {
        compact = `+${compact.slice(2)}`;
    }

    const flags = [];
    let score = 0;
    let classification = "standard_domestic";
    let originNote = "Indian Domestic Number (+91)";

    const lowerClaim = String(claimedEntity || "").toLowerCase();
    const claimsIndianAuthority = [
        "police",
        "cbi",
        "ed",
        "customs",
        "rbi",
        "court",
        "trai",
        "cyber",
        "sbi",
        "hdfc",
        "icici",
        "bank",
        "income tax",
    ].some((kw) => lowerClaim.includes(kw));

    const sortedPrefixes = Object.keys(HIGH_RISK_ISD_PREFIXES).sort(
        (a, b) => b.length - a.length
    );
    const matchedPrefix = sortedPrefixes.find((p) => compact.startsWith(p));

    if (matchedPrefix) {
        classification = "international_voip_gateway";
        originNote = HIGH_RISK_ISD_PREFIXES[matchedPrefix];
        score += 45;
        flags.push({
            code: "INTERNATIONAL_VOIP_GATEWAY",
            severity: "critical",
            title: `International / Virtual VoIP Prefix (${matchedPrefix})`,
            detail: originNote,
        });
        if (claimsIndianAuthority) {
            score += 30;
            flags.push({
                code: "FOREIGN_CALLER_CLAIMING_INDIAN_AUTHORITY",
                severity: "critical",
                title: "Foreign Prefix Impersonating Indian Authority / Bank",
                detail: `Caller claims to represent '${claimedEntity}' from an international ${matchedPrefix} line.`,
            });
        }
    } else if (compact.startsWith("+") && !compact.startsWith("+91")) {
        classification = "foreign_isd";
        originNote = "Non-Indian International Prefix";
        score += 35;
        flags.push({
            code: "NON_INDIAN_ISD_PREFIX",
            severity: "high",
            title: "Non-Indian International Caller ID",
            detail: `Number '${raw}' originates outside +91.`,
        });
    } else {
        const national = compact.replace(/^(?:\+91|91|0)/, "");
        if (national.startsWith("140")) {
            classification = "trai_140_telemarketing";
            originNote = "TRAI 140-Series Promotional Telemarketing Trunk";
            score += 25;
            flags.push({
                code: "TRAI_140_TELEMARKETING_SERIES",
                severity: "medium",
                title: "140-Series Telemarketing Line",
                detail:
                    "140-series numbers are promotional telemarketers, never law enforcement or urgent fraud desks.",
            });
        } else if (national.startsWith("160")) {
            classification = "trai_160_service_transactional";
            originNote =
                "TRAI 160-Series Registered Service / Transactional Voice Line";
            score = 0;
        } else if (/^[6-9]\d{9}$/.test(national) && claimsIndianAuthority) {
            classification = "unverified_10digit_mobile";
            originNote = "10-Digit Personal Mobile Subscriber Line";
            score += 35;
            flags.push({
                code: "PERSONAL_MOBILE_CLAIMING_OFFICIAL_DESK",
                severity: "high",
                title: "Personal 10-Digit Mobile Claiming Official / Police Identity",
                detail:
                    "Official police stations, CBI, RBI, and bank customer care desks do not initiate official summons or KYC blocks from personal 10-digit mobile numbers.",
            });
        }
    }

    return {
        provided: true,
        raw_number: raw,
        normalized: compact,
        classification,
        origin_note: originNote,
        risk_score: Math.min(100, score),
        flags,
    };
}

export function verifyTelecomLocally({
    smsHeader = "",
    callerNumber = "",
    claimedEntity = "",
}) {
    const cleanHeader = String(smsHeader || "").trim();
    const cleanNumber = String(callerNumber || "").trim();
    if (!cleanHeader && !cleanNumber) {
        throw new Error("Enter an SMS DLT header, a caller phone number, or both.");
    }

    const headerReport = inspectDltHeaderLocally(cleanHeader, claimedEntity);
    const callerReport = inspectCallerNumberLocally(cleanNumber, claimedEntity);

    const combinedScore = Math.min(
        100,
        Math.max(headerReport.risk_score, callerReport.risk_score) +
        (headerReport.risk_score > 0 && callerReport.risk_score > 0 ? 15 : 0)
    );

    const allFlags = [...headerReport.flags, ...callerReport.flags];
    let verdict = "verified_or_standard_origin";
    let recommendation =
        "Header or prefix matches standard institutional patterns. Still never share OTPs, PINs, or screen access.";

    if (combinedScore >= 65) {
        verdict = "spoofed_impersonation_detected";
        recommendation =
            "CONFIRMED TELECOM SPOOFING INDICATORS. Block sender/caller immediately and report on Sanchar Saathi (Chakshu) / 1930.";
    } else if (combinedScore >= 30) {
        verdict = "suspicious_unverified_origin";
        recommendation =
            "Unverified sender/caller origin. Call the official helpline printed on the back of your bank card or official .gov.in portal.";
    }

    return {
        risk_score: combinedScore,
        verdict,
        recommendation,
        claimed_entity: String(claimedEntity || "").trim() || null,
        sms_header_analysis: headerReport,
        caller_number_analysis: callerReport,
        flags: allFlags,
    };
}