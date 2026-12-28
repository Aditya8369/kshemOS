const FREEMAIL_DOMAINS = new Set([
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
]);

export const SAMPLE_INCIDENT_CASES = [
    {
        case_id: "INC-2026-101",
        district: "Pune",
        amount_inr: 145000,
        typology: "digital_arrest",
        notes:
            "Caller used +91 98204-41190 and sent notice from https://www.cbi-clearance.xyz. Paid to 918020045112890 and refund.desk@okicici.",
    },
    {
        case_id: "INC-2026-102",
        district: "Mumbai",
        amount_inr: 210000,
        typology: "customs_parcel",
        notes:
            "Same scammer called from 09820441190 demanding RTGS to A/C 918020045112890.",
    },
    {
        case_id: "INC-2026-103",
        district: "Nashik",
        amount_inr: 65000,
        typology: "kyc_phishing",
        notes:
            "SMS linked to cbi-clearance.xyz and requested UPI to REFUND.DESK@okicici.",
    },
    {
        case_id: "INC-2026-104",
        district: "Nagpur",
        amount_inr: 42000,
        typology: "task_scam",
        notes:
            "Unlinked case with phone +91-9765011223 and handle hr.bot@ybl.",
    },
];

export function canonicalizePhone(raw) {
    const digits = String(raw || "").replace(/\D/g, "");
    if (digits.length === 10 && /^[6-9]/.test(digits)) return `+91${digits}`;
    if (digits.length === 11 && digits.startsWith("0") && /^[6-9]/.test(digits.slice(1))) {
        return `+91${digits.slice(1)}`;
    }
    if (digits.length === 12 && digits.startsWith("91") && /^[6-9]/.test(digits.slice(2))) {
        return `+${digits}`;
    }
    if (digits.length >= 8 && digits.length <= 15) return `+${digits}`;
    return null;
}

export function canonicalizeVpa(raw) {
    const cleaned = String(raw || "").trim().toLowerCase();
    if (!cleaned.includes("@")) return null;
    const [user, handle] = cleaned.split("@", 2);
    if (!user || !handle || FREEMAIL_DOMAINS.has(handle)) return null;
    return `${user}@${handle}`;
}

export function canonicalizeDomain(raw) {
    let text = String(raw || "").trim().toLowerCase();
    if (!text) return null;
    try {
        if (text.includes("://")) {
            text = new URL(text).hostname.toLowerCase();
        } else {
            text = text.split("/")[0].split(":")[0];
        }
    } catch {
        text = text.split("/")[0].split(":")[0];
    }
    if (text.startsWith("www.")) text = text.slice(4);
    if (!text.includes(".") || FREEMAIL_DOMAINS.has(text)) return null;
    return text;
}

export function canonicalizeAccount(raw) {
    const digits = String(raw || "").replace(/\D/g, "");
    if (digits.length < 9 || digits.length > 18) return null;
    if (digits.length === 10 && /^[6-9]/.test(digits)) return null;
    return digits;
}

export function extractEntitiesFromCase(item) {
    const phones = new Set();
    const vpas = new Set();
    const domains = new Set();
    const accounts = new Set();

    const text = String(item.notes || "");
    const phoneMatches = text.match(/(?:\+?91[\s-]?)?0?[6-9]\d{4}[\s-]?\d{5}|\+\d{1,3}[\s-]?\d{6,12}/g) || [];
    phoneMatches.forEach((p) => {
        const cp = canonicalizePhone(p);
        if (cp) phones.add(cp);
    });

    const vpaMatches = text.match(/\b[a-zA-Z0-9._-]{2,256}@[a-zA-Z][a-zA-Z0-9.-]{1,64}\b/g) || [];
    vpaMatches.forEach((v) => {
        const cv = canonicalizeVpa(v);
        if (cv) vpas.add(cv);
    });

    const domMatches =
        text.match(/(?:https?:\/\/)?[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:com|in|co\.in|org|net|xyz|top|online|shop|site|gov\.in|nic\.in)/gi) ||
        [];
    domMatches.forEach((d) => {
        const cd = canonicalizeDomain(d);
        if (cd) domains.add(cd);
    });

    const accMatches = text.match(/\b\d{9,18}\b/g) || [];
    accMatches.forEach((a) => {
        const ca = canonicalizeAccount(a);
        if (ca) accounts.add(ca);
    });

    return {
        phones: [...phones].sort(),
        vpas: [...vpas].sort(),
        domains: [...domains].sort(),
        accounts: [...accounts].sort(),
    };
}

export function correlateCasesLocally(cases = []) {
    if (!cases || cases.length === 0) {
        throw new Error("Add at least one incident case to correlate.");
    }

    const normalizedCases = [];
    const entityToCases = new Map();

    cases.forEach((raw, idx) => {
        const caseId = String(raw.case_id || `CASE-${String(idx + 1).padStart(3, "0")}`)
            .trim()
            .toUpperCase();
        const entities = extractEntitiesFromCase(raw);
        normalizedCases.push({
            case_id: caseId,
            district: String(raw.district || "Unknown").trim(),
            amount_inr: Math.max(0, Number(raw.amount_inr) || 0),
            typology: String(raw.typology || "general_fraud").trim(),
            entities,
        });

        Object.entries(entities).forEach(([kind, vals]) => {
            vals.forEach((val) => {
                const key = `${kind}:${val}`;
                if (!entityToCases.has(key)) entityToCases.set(key, []);
                entityToCases.get(key).push(caseId);
            });
        });
    });

    const parent = {};
    normalizedCases.forEach((c) => {
        parent[c.case_id] = c.case_id;
    });

    const find = (x) => {
        while (parent[x] !== x) {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }
        return x;
    };
    const union = (a, b) => {
        const ra = find(a);
        const rb = find(b);
        if (ra !== rb) parent[rb] = ra;
    };

    const sharedEntities = [];
    for (const [key, ids] of entityToCases.entries()) {
        const uniqueIds = [...new Set(ids)].sort();
        if (uniqueIds.length > 1) {
            const [type, canonicalValue] = key.split(":", 2);
            sharedEntities.push({
                type,
                canonical_value: canonicalValue,
                case_ids: uniqueIds,
                overlap_count: uniqueIds.length,
            });
            uniqueIds.slice(1).forEach((other) => union(uniqueIds[0], other));
        }
    }

    const clusters = new Map();
    normalizedCases.forEach((c) => {
        const root = find(c.case_id);
        if (!clusters.has(root)) clusters.set(root, []);
        clusters.get(root).push(c);
    });

    const threads = [...clusters.values()]
        .sort((a, b) => b.length - a.length)
        .map((members, idx) => {
            const memberIds = members.map((m) => m.case_id).sort();
            const memberSet = new Set(memberIds);
            const threadShared = sharedEntities.filter((e) =>
                e.case_ids.every((id) => memberSet.has(id))
            );
            return {
                thread_id: `THREAD-${String(idx + 1).padStart(2, "0")}`,
                case_count: members.length,
                is_linked_ring: members.length > 1,
                case_ids: memberIds,
                districts: [...new Set(members.map((m) => m.district))].sort(),
                total_disputed_inr: members.reduce((sum, m) => sum + m.amount_inr, 0),
                shared_entities: threadShared,
                cases: members,
            };
        });

    sharedEntities.sort((a, b) => b.overlap_count - a.overlap_count);

    return {
        total_cases: normalizedCases.length,
        linked_thread_count: threads.filter((t) => t.is_linked_ring).length,
        total_thread_count: threads.length,
        shared_entity_count: sharedEntities.length,
        shared_entities: sharedEntities,
        threads,
    };
}