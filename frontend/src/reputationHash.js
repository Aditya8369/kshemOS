const STORAGE_KEY = "kshemos_reputation_registry_v1";

const BASE_URL = import.meta.env?.VITE_API_URL?.replace(/\/$/, "") || "";

export const CAMPAIGN_CATEGORIES = [
    { id: "digital_arrest", label: "Digital Arrest / Fake Police" },
    { id: "customs", label: "Customs / Seized Parcel" },
    { id: "courier", label: "Courier / FedEx Delivery Scam" },
    { id: "kyc", label: "Bank KYC / SIM Block" },
    { id: "investment", label: "Task / Investment Fraud" },
    { id: "other", label: "Other Financial Scam" },
];

export const SAMPLE_REPUTATION_QUERIES = [
    { label: "Flagged Digital Arrest Caller", value: "+919820441190" },
    { label: "Flagged Refund VPA", value: "customs.refund.desk@okicici" },
    { label: "KYC Phishing Handle", value: "kyc.update.helpdesk@ybl" },
    { label: "Unreported Clean Number", value: "+919811122233" },
];

export function normalizeIdentifier(rawIdentifier) {
    const cleaned = String(rawIdentifier || "").trim().toLowerCase();
    if (!cleaned) {
        throw new Error("Enter a phone number or UPI VPA handle.");
    }

    if (cleaned.includes("@")) {
        const vpa = cleaned.replace(/\s+/g, "");
        if (!/^[a-z0-9._-]{2,}@[a-z0-9.-]{2,}$/.test(vpa)) {
            throw new Error("Invalid UPI VPA format (expected user@bank).");
        }
        return { normalized: vpa, type: "vpa" };
    }

    const digits = cleaned.replace(/[^\d+]/g, "");
    let normalizedPhone = "";
    if (digits.startsWith("+91") && digits.length === 13) {
        normalizedPhone = digits;
    } else if (digits.length === 10 && /^[6-9]/.test(digits)) {
        normalizedPhone = `+91${digits}`;
    } else if (digits.startsWith("91") && digits.length === 12) {
        normalizedPhone = `+${digits}`;
    } else if (digits.length >= 7) {
        normalizedPhone = digits.startsWith("+") ? digits : `+${digits}`;
    } else {
        throw new Error("Provide a valid 10-digit mobile number or UPI VPA.");
    }

    return { normalized: normalizedPhone, type: "phone" };
}

export async function sha256Hex(text) {
    if (globalThis.crypto?.subtle) {
        const encoded = new TextEncoder().encode(text);
        const digest = await globalThis.crypto.subtle.digest("SHA-256", encoded);
        return Array.from(new Uint8Array(digest))
            .map((b) => b.toString(16).padStart(2, "0"))
            .join("");
    }
    let h1 = 0xdeadbeef;
    let h2 = 0x41c6ce57;
    for (let i = 0; i < text.length; i += 1) {
        const ch = text.charCodeAt(i);
        h1 = Math.imul(h1 ^ ch, 2654435761);
        h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    const combined =
        (h1 >>> 0).toString(16).padStart(8, "0") +
        (h2 >>> 0).toString(16).padStart(8, "0");
    return combined.repeat(4).slice(0, 64);
}

function maskPreview(normalized, type) {
    if (type === "vpa") {
        const [user, domain] = normalized.split("@");
        const head = user.length >= 2 ? user.slice(0, 2) : user.slice(0, 1);
        return `${head}***@${domain}`;
    }
    if (normalized.length >= 6) {
        return `${normalized.slice(0, 4)}****${normalized.slice(-2)}`;
    }
    return "***";
}

function scoreRecord(record) {
    const count = Number(record.report_count || 0);
    const categories = record.categories || {};

    let reputation_score = 100;
    let badge = "unreported";
    let risk_level = "unknown";
    let summary = "No community fraud reports logged for this identifier yet.";

    if (count >= 15) {
        reputation_score = Math.max(5, 25 - Math.min(20, count - 15));
        badge = "confirmed_scam_ring";
        risk_level = "critical";
        summary = `Flagged ${count} times across active scam campaigns. Do not engage or transfer funds.`;
    } else if (count >= 5) {
        reputation_score = Math.max(26, 55 - (count - 5) * 3);
        badge = "high_risk_reported";
        risk_level = "high";
        summary = `Multiple independent citizens (${count} reports) flagged this identifier.`;
    } else if (count > 0) {
        reputation_score = Math.max(56, 80 - count * 5);
        badge = "watch_list";
        risk_level = "medium";
        summary = `Early warning: ${count} community report(s) recorded. Verify independently.`;
    }

    let dominant_category = null;
    let topCount = -1;
    for (const [cat, c] of Object.entries(categories)) {
        if (c > topCount) {
            topCount = c;
            dominant_category = cat;
        }
    }

    return {
        identifier_hash: record.identifier_hash,
        identifier_type: record.identifier_type,
        masked_preview: record.masked_preview,
        report_count: count,
        reputation_score,
        badge,
        risk_level,
        dominant_category,
        categories,
        last_reported_at: record.last_reported_at || null,
        summary,
    };
}

async function getInitialSeedMap() {
    const seeds = [
        {
            raw: "+919820441190",
            count: 24,
            categories: { digital_arrest: 16, customs: 8 },
            last: "2026-12-03T18:40:00Z",
        },
        {
            raw: "customs.refund.desk@okicici",
            count: 19,
            categories: { customs: 12, courier: 7 },
            last: "2026-12-04T04:15:00Z",
        },
        {
            raw: "+911408829104",
            count: 9,
            categories: { kyc: 6, digital_arrest: 3 },
            last: "2026-12-02T11:20:00Z",
        },
        {
            raw: "kyc.update.helpdesk@ybl",
            count: 3,
            categories: { kyc: 3 },
            last: "2026-12-01T09:05:00Z",
        },
    ];

    const map = {};
    for (const item of seeds) {
        const { normalized, type } = normalizeIdentifier(item.raw);
        const hash = await sha256Hex(normalized);
        map[hash] = {
            identifier_hash: hash,
            identifier_type: type,
            masked_preview: maskPreview(normalized, type),
            report_count: item.count,
            categories: item.categories,
            last_reported_at: item.last,
        };
    }
    return map;
}

async function readLocalStore() {
    try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (raw) return JSON.parse(raw);
    } catch {
        // Ignore storage read errors
    }
    const seeded = await getInitialSeedMap();
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(seeded));
    } catch {
        // Ignore storage write errors
    }
    return seeded;
}

function writeLocalStore(map) {
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
    } catch {
        // Ignore storage write errors
    }
}

export async function lookupReputationLocally(rawIdentifier) {
    const { normalized, type } = normalizeIdentifier(rawIdentifier);
    const hash = await sha256Hex(normalized);
    const store = await readLocalStore();

    if (store[hash]) {
        return scoreRecord(store[hash]);
    }

    return scoreRecord({
        identifier_hash: hash,
        identifier_type: type,
        masked_preview: maskPreview(normalized, type),
        report_count: 0,
        categories: {},
        last_reported_at: null,
    });
}

export async function submitReportLocally(rawIdentifier, category) {
    const { normalized, type } = normalizeIdentifier(rawIdentifier);
    const hash = await sha256Hex(normalized);
    const store = await readLocalStore();
    const now = new Date().toISOString();

    if (!store[hash]) {
        store[hash] = {
            identifier_hash: hash,
            identifier_type: type,
            masked_preview: maskPreview(normalized, type),
            report_count: 0,
            categories: {},
            last_reported_at: now,
        };
    }

    store[hash].report_count += 1;
    store[hash].categories[category] = (store[hash].categories[category] || 0) + 1;
    store[hash].last_reported_at = now;
    writeLocalStore(store);

    return scoreRecord(store[hash]);
}

export async function listTrendingLocally(limit = 6) {
    const store = await readLocalStore();
    return Object.values(store)
        .sort((a, b) => (b.report_count || 0) - (a.report_count || 0))
        .slice(0, limit)
        .map(scoreRecord);
}

/* Backend trending: GET /api/reputation/trending -> { items: [...] } envelope. */
export async function fetchTrendingBackend(limit = 5) {
    const res = await fetch(`${BASE_URL}/api/reputation/trending?limit=${limit}`);
    if (!res.ok) throw new Error(`Trending fetch failed (${res.status}).`);
    const body = await res.json();
    return body?.items ?? body ?? [];
}