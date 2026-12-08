const URL_EXTRACT_REGEX = /(https?:\/\/[^\s<>'"()]+)/gi;

const URL_SHORTENERS = new Set([
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "rb.gy",
    "cutt.ly",
    "is.gd",
    "shorturl.at",
    "ow.ly",
    "tiny.cc",
    "v.gd",
    "rebrand.ly",
]);

const OFFICIAL_BRAND_DOMAINS = {
    sbi: ["sbi.co.in", "onlinesbi.sbi"],
    hdfc: ["hdfcbank.com"],
    icici: ["icicibank.com"],
    axis: ["axisbank.com"],
    kotak: ["kotak.com"],
    pnb: ["pnbindia.in"],
    bob: ["bankofbaroda.in"],
    canara: ["canarabank.com"],
    rbi: ["rbi.org.in"],
    uidai: ["uidai.gov.in", "myaadhaar.uidai.gov.in"],
    epfo: ["epfindia.gov.in"],
    irctc: ["irctc.co.in"],
    incometax: ["incometax.gov.in"],
    parivahan: ["parivahan.gov.in", "echallan.parivahan.gov.in"],
    indiapost: ["indiapost.gov.in"],
    cybercrime: ["cybercrime.gov.in"],
    pmkisan: ["pmkisan.gov.in"],
};

const SUSPICIOUS_TLDS = [
    ".xyz",
    ".top",
    ".club",
    ".online",
    ".site",
    ".live",
    ".buzz",
    ".click",
    ".link",
    ".tk",
    ".ml",
    ".ga",
    ".cf",
    ".gq",
    ".shop",
    ".icu",
];

const LURE_KEYWORDS = [
    "kyc",
    "pan",
    "account blocked",
    "account suspended",
    "challan",
    "rto",
    "pm kisan",
    "electricity bill",
    "power disconnect",
    "customs",
    "parcel",
    "reward points",
    "redeem",
    "apk",
    "update app",
    "urgent",
    "24 hours",
    "verify immediately",
];

const DANGEROUS_EXTENSIONS = [".apk", ".exe", ".scr", ".bat", ".vbs", ".zip"];

export const SAMPLE_SMISHING_MESSAGES = [
    {
        label: "Fake RTO Challan .APK Lure",
        message_text:
            "URGENT: Traffic violation challan #MH12-9041 is pending. Download and install RTO_eChallan_Verify.apk immediately to avoid license suspension: http://par1vahan-echallan.xyz/files/RTO_eChallan_Verify.apk",
    },
    {
        label: "Lookalike SBI KYC Homoglyph",
        message_text:
            "Dear Customer, your YONO SBI account will be blocked in 24 hours due to pending PAN KYC. Verify immediately at https://sb1-kyc-update.online/login?ref=urgent",
    },
    {
        label: "Official Income Tax Portal",
        message_text:
            "Your e-Filing acknowledgement is ready. Log in directly at https://www.incometax.gov.in/iec/foportal/ to view your statement.",
    },
];

function normalizeConfusables(hostname) {
    const map = {
        0: "o",
        1: "i",
        3: "e",
        4: "a",
        5: "s",
        7: "t",
        8: "b",
        "@": "a",
        $: "s",
    };
    return hostname
        .toLowerCase()
        .replace(/[0134578@$]/g, (ch) => map[ch] || ch)
        .replace(/-/g, "");
}

function inspectSingleUrlLocally(rawUrl) {
    let decoded = rawUrl.trim().replace(/[.,;:!?]+$/, "");
    try {
        decoded = decodeURIComponent(decoded);
    } catch {
        // Keep raw string if malformed percent-encoding is present
    }

    let parsed;
    try {
        parsed = new URL(decoded.includes("://") ? decoded : `http://${decoded}`);
    } catch {
        return {
            raw_url: rawUrl,
            scheme: "unknown",
            hostname: decoded,
            path: "/",
            query_params: {},
            matched_brand: null,
            is_verified_official_domain: false,
            url_risk_score: 40,
            flags: [
                {
                    code: "MALFORMED_URI",
                    severity: "medium",
                    title: "Malformed or Obfuscated URI",
                    detail: "Link structure could not be parsed cleanly as a standard URL.",
                },
            ],
        };
    }

    const scheme = parsed.protocol.replace(":", "").toLowerCase();
    const hasUserinfo = Boolean(parsed.username || parsed.password);
    const hostname = parsed.hostname.toLowerCase();
    const path = parsed.pathname || "/";
    const queryParams = Object.fromEntries(parsed.searchParams.entries());

    const flags = [];
    let score = 0;

    if (hasUserinfo) {
        score += 35;
        flags.push({
            code: "USERINFO_OBFUSCATION",
            severity: "critical",
            title: "URL Authority Masking (@ Trick)",
            detail:
                "Embeds a trusted-looking prefix before '@' while redirecting to a different host.",
        });
    }

    if (/^\d{1,3}(\.\d{1,3}){3}$/.test(hostname)) {
        score += 35;
        flags.push({
            code: "RAW_IP_HOST",
            severity: "critical",
            title: "Direct IPv4 Address Host",
            detail: `Uses raw IP (${hostname}) instead of an institutional domain.`,
        });
    }

    if (hostname.startsWith("xn--") || hostname.includes(".xn--")) {
        score += 35;
        flags.push({
            code: "PUNYCODE_IDN_HOMOGLYPH",
            severity: "critical",
            title: "Internationalized Punycode Domain",
            detail:
                "Uses xn-- encoding often abused for visual homoglyph spoofing.",
        });
    }

    if (URL_SHORTENERS.has(hostname)) {
        score += 25;
        flags.push({
            code: "SHORTENED_REDIRECT_LINK",
            severity: "medium",
            title: "Opaque URL Shortener",
            detail: `Hides final destination behind shortener (${hostname}).`,
        });
    }

    const lowerPath = path.toLowerCase();
    if (DANGEROUS_EXTENSIONS.some((ext) => lowerPath.endsWith(ext))) {
        score += 45;
        flags.push({
            code: "APK_SIDELOAD_LURE",
            severity: "critical",
            title: "Malicious App / APK Sideloading Payload",
            detail: `Direct executable/package download detected in path (${path}). Banks and RTOs never distribute apps via SMS APK links.`,
        });
    }

    if (SUSPICIOUS_TLDS.some((tld) => hostname.endsWith(tld))) {
        score += 20;
        flags.push({
            code: "HIGH_RISK_TLD",
            severity: "medium",
            title: "High-Abuse Top-Level Domain",
            detail: `Domain (${hostname}) uses a TLD frequently associated with disposable phishing kits.`,
        });
    }

    const skeleton = normalizeConfusables(hostname);
    let matchedBrand = null;
    let isOfficial = false;

    for (const [brand, officialList] of Object.entries(OFFICIAL_BRAND_DOMAINS)) {
        if (
            officialList.some(
                (dom) => hostname === dom || hostname.endsWith(`.${dom}`)
            )
        ) {
            matchedBrand = brand;
            isOfficial = true;
            break;
        }
        if (skeleton.includes(brand)) {
            matchedBrand = brand;
            isOfficial = false;
            score += 40;
            flags.push({
                code: "BRAND_HOMOGLYPH_IMPERSONATION",
                severity: "critical",
                title: `Lookalike / Homoglyph Domain Impersonating ${brand.toUpperCase()}`,
                detail: `Host '${hostname}' mimics '${brand}' (official: ${officialList.join(", ")}).`,
            });
            break;
        }
    }

    if (scheme === "http" && !isOfficial) {
        score += 15;
        flags.push({
            code: "UNENCRYPTED_HTTP",
            severity: "medium",
            title: "Unencrypted HTTP Transport",
            detail: "Link lacks HTTPS encryption.",
        });
    }

    if (isOfficial && flags.length === 0) {
        score = 0;
    }

    return {
        raw_url: rawUrl,
        scheme,
        hostname,
        path,
        query_params: queryParams,
        matched_brand: matchedBrand,
        is_verified_official_domain: isOfficial,
        url_risk_score: Math.min(100, score),
        flags,
    };
}

export function analyzeSmishingLocally({ messageText = "", url = "" }) {
    const combinedText = String(messageText || "").trim();
    const explicitUrl = String(url || "").trim();

    const matches = combinedText.match(URL_EXTRACT_REGEX) || [];
    const extractedUrls = [...matches];
    if (explicitUrl && !extractedUrls.includes(explicitUrl)) {
        extractedUrls.unshift(explicitUrl);
    }

    if (!combinedText && extractedUrls.length === 0) {
        throw new Error("Enter an SMS/WhatsApp message or a suspicious URL first.");
    }

    const inspectedUrls = extractedUrls
        .slice(0, 8)
        .map((u) => inspectSingleUrlLocally(u));

    const lowerMsg = `${combinedText} ${explicitUrl}`.toLowerCase();
    const matchedLureKeywords = [
        ...new Set(LURE_KEYWORDS.filter((kw) => lowerMsg.includes(kw))),
    ].sort();

    const maxUrlScore = inspectedUrls.reduce(
        (max, item) => Math.max(max, item.url_risk_score),
        0
    );
    const lureBonus = Math.min(35, matchedLureKeywords.length * 10);

    let totalScore = 0;
    if (
        inspectedUrls.length > 0 &&
        inspectedUrls.every((u) => u.is_verified_official_domain) &&
        maxUrlScore === 0
    ) {
        totalScore = Math.min(20, Math.floor(lureBonus / 2));
    } else {
        totalScore = Math.min(100, maxUrlScore + lureBonus);
    }

    const allFlags = inspectedUrls.flatMap((item) => item.flags);
    if (matchedLureKeywords.length > 0) {
        allFlags.push({
            code: "URGENCY_SOCIAL_ENGINEERING",
            severity: matchedLureKeywords.length >= 2 ? "high" : "medium",
            title: "Social-Engineering Urgency / Lure Keywords",
            detail: `Detected smishing triggers: ${matchedLureKeywords.join(", ")}.`,
        });
    }

    let riskBand = "low";
    let recommendation =
        "No lookalike domains, APK payloads, or smishing lures detected.";

    if (totalScore >= 70) {
        riskBand = "critical";
        recommendation =
            "DO NOT TAP LINK OR INSTALL APK. Delete the message and report the sender on Sanchar Saathi (Chakshu) / 1930.";
    } else if (totalScore >= 40) {
        riskBand = "high";
        recommendation =
            "Likely smishing attempt. Open your official bank or government app directly instead of using this link.";
    } else if (totalScore >= 20) {
        riskBand = "medium";
        recommendation =
            "Unverified link or urgency cue detected. Confirm via official customer care before proceeding.";
    }

    return {
        risk_score: totalScore,
        risk_band: riskBand,
        recommendation,
        url_count: inspectedUrls.length,
        inspected_urls: inspectedUrls,
        matched_lure_keywords: matchedLureKeywords,
        flags: allFlags,
    };
}