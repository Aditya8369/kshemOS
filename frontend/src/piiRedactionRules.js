export const PII_CATEGORIES = [
    { id: "AADHAAR", label: "Aadhaar (12-digit)" },
    { id: "PAN", label: "PAN Card" },
    { id: "IFSC", label: "IFSC Code" },
    { id: "EMAIL", label: "Email Address" },
    { id: "UPI_VPA", label: "UPI VPA Handle" },
    { id: "PHONE", label: "Indian Mobile" },
    { id: "ACCOUNT", label: "Bank Account No." },
];

const PII_REGEX_RULES = [
    { category: "AADHAAR", regex: /\b[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}\b/g },
    { category: "PAN", regex: /\b[A-Z]{5}[0-9]{4}[A-Z]\b/g },
    { category: "IFSC", regex: /\b[A-Z]{4}0[A-Z0-9]{6}\b/g },
    { category: "EMAIL", regex: /\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b/g },
    { category: "UPI_VPA", regex: /\b[a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9.-]{1,64}\b/g },
    { category: "PHONE", regex: /(?:\+91[\s-]?|0)?\b[6-9]\d{4}[\s-]?\d{5}\b/g },
    { category: "ACCOUNT", regex: /\b\d{9,18}\b/g },
];

export const SAMPLE_SCAM_TRANSCRIPT = `Caller claimed to be from Cyber Wing and contacted victim on +91 98204-41190 and victim.help@gmail.com.
Victim shared PAN ABCDE1234F and transferred INR 95,000 to A/C 918020045112890 (IFSC: ICIC0001024).
Follow-up UPI demand sent to refund.desk@okicici. Repeat call from 09820441190.`;

export function redactPiiLocally(rawText, enabledCategories = null) {
    const text = String(rawText || "");
    if (!text.trim()) {
        throw new Error("Paste text to redact.");
    }

    const active = new Set(
        (enabledCategories || PII_CATEGORIES.map((c) => c.id)).map((c) =>
            String(c).toUpperCase()
        )
    );

    const counters = {};
    const valueToToken = new Map();
    const tokenMap = {};
    let redacted = text;

    for (const { category, regex } of PII_REGEX_RULES) {
        if (!active.has(category)) continue;

        redacted = redacted.replace(regex, (match) => {
            if (match.startsWith("[") && match.endsWith("]")) return match;
            if (category === "UPI_VPA" && match.split("@")[1]?.includes(".")) {
                return match;
            }

            const normKey = `${category}:${match.replace(/\s+/g, " ").trim().toLowerCase()}`;
            if (valueToToken.has(normKey)) {
                return valueToToken.get(normKey);
            }

            counters[category] = (counters[category] || 0) + 1;
            const token = `[${category}_${counters[category]}]`;
            valueToToken.set(normKey, token);
            tokenMap[token] = match;
            return token;
        });
    }

    const totalRedactions = Object.values(counters).reduce((s, n) => s + n, 0);
    return {
        redacted_text: redacted,
        token_map: tokenMap,
        counts_by_category: counters,
        total_redactions: totalRedactions,
        enabled_categories: [...active].sort(),
    };
}

export function restorePiiLocally(redactedText, tokenMap = {}) {
    let restored = String(redactedText || "");
    let restoredCount = 0;

    for (const [token, original] of Object.entries(tokenMap || {})) {
        if (restored.includes(token)) {
            restored = restored.split(token).join(original);
            restoredCount += 1;
        }
    }

    return {
        restored_text: restored,
        tokens_restored: restoredCount,
    };
}