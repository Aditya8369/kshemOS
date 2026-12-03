const GUARDIANS_STORAGE_KEY = "kshemos_suraksha_guardians_v1";
const ALERTS_STORAGE_KEY = "kshemos_suraksha_sos_alerts_v1";
const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const DEFAULT_GUARDIANS = [
    {
        guardian_id: "GRD-1001",
        name: "Aarav Sharma",
        relation: "Spouse",
        phone: "+91-9820112233",
        channel: "SMS + WhatsApp",
    },
];

function readLocalJson(key, fallback) {
    try {
        const raw = window.localStorage.getItem(key);
        return raw ? JSON.parse(raw) : fallback;
    } catch {
        return fallback;
    }
}

function writeLocalJson(key, value) {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
        // Ignore storage quota errors in restricted browser contexts
    }
}

export async function fetchGuardians() {
    if (API_BASE) {
        try {
            const res = await fetch(`${API_BASE}/api/guardian/contacts`);
            if (res.ok) {
                const data = await res.json();
                writeLocalJson(GUARDIANS_STORAGE_KEY, data);
                return { guardians: data, mode: "backend" };
            }
        } catch {
            // Fall back to local storage
        }
    }
    const local = readLocalJson(GUARDIANS_STORAGE_KEY, DEFAULT_GUARDIANS);
    return { guardians: local, mode: "local" };
}

export async function addGuardianContact({ name, relation, phone, channel }) {
    const payload = {
        name: String(name || "").trim(),
        relation: String(relation || "Family").trim(),
        phone: String(phone || "").trim(),
        channel: String(channel || "SMS + WhatsApp").trim(),
    };

    if (!payload.name || !payload.phone) {
        throw new Error("Guardian name and phone number are required.");
    }

    if (API_BASE) {
        try {
            const res = await fetch(`${API_BASE}/api/guardian/contacts`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            if (res.ok) {
                const created = await res.json();
                const existing = readLocalJson(GUARDIANS_STORAGE_KEY, DEFAULT_GUARDIANS);
                writeLocalJson(GUARDIANS_STORAGE_KEY, [...existing, created]);
                return { guardian: created, mode: "backend" };
            }
        } catch {
            // Fall back to local storage
        }
    }

    const localCreated = {
        guardian_id: `GRD-${Math.random().toString(16).slice(2, 8).toUpperCase()}`,
        ...payload,
    };
    const existing = readLocalJson(GUARDIANS_STORAGE_KEY, DEFAULT_GUARDIANS);
    writeLocalJson(GUARDIANS_STORAGE_KEY, [...existing, localCreated]);
    return { guardian: localCreated, mode: "local" };
}

export async function deleteGuardianContact(guardianId) {
    if (API_BASE) {
        try {
            await fetch(`${API_BASE}/api/guardian/contacts/${encodeURIComponent(guardianId)}`, {
                method: "DELETE",
            });
        } catch {
            // Continue removing locally
        }
    }
    const existing = readLocalJson(GUARDIANS_STORAGE_KEY, DEFAULT_GUARDIANS);
    writeLocalJson(
        GUARDIANS_STORAGE_KEY,
        existing.filter((g) => g.guardian_id !== guardianId)
    );
}

export async function dispatchSilentSosAlert({
    scamScore,
    callerClaims,
    callerNumber,
    region,
    notes,
}) {
    const clampedScore = Math.max(0, Math.min(100, Number(scamScore) || 0));
    const payload = {
        scam_score: clampedScore,
        caller_claims: String(callerClaims || "Digital Arrest / Authority Threat").trim(),
        caller_number: String(callerNumber || "").trim() || null,
        region: String(region || "National").trim(),
        notes: String(notes || "").trim() || null,
    };

    if (API_BASE) {
        try {
            const res = await fetch(`${API_BASE}/api/guardian/sos`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            if (res.ok) {
                const record = await res.json();
                const prev = readLocalJson(ALERTS_STORAGE_KEY, []);
                writeLocalJson(ALERTS_STORAGE_KEY, [record, ...prev].slice(0, 20));
                return { alert: record, mode: "backend" };
            }
        } catch {
            // Fall back to local generation
        }
    }

    const guardians = readLocalJson(GUARDIANS_STORAGE_KEY, DEFAULT_GUARDIANS);
    const triagePriority =
        clampedScore >= 70 ? "critical" : clampedScore >= 40 ? "high" : "elevated";

    const localRecord = {
        alert_id: `SOS-${Math.random().toString(16).slice(2, 8).toUpperCase()}`,
        incident_id: `INC-${Math.random().toString(16).slice(2, 6).toUpperCase()}`,
        timestamp: new Date().toISOString(),
        triage_priority: triagePriority,
        snapshot: {
            active_scam_score: clampedScore,
            caller_claims: payload.caller_claims,
            caller_number: payload.caller_number || "Unknown",
            region: payload.region,
            notes: payload.notes,
        },
        guardians_notified: guardians.map((g) => ({
            guardian_id: g.guardian_id,
            name: g.name,
            phone: g.phone,
            channel: g.channel,
            delivery_status: "dispatched_offline_queue",
        })),
        officer_queue_status: "escalated_for_immediate_callback",
    };

    const prev = readLocalJson(ALERTS_STORAGE_KEY, []);
    writeLocalJson(ALERTS_STORAGE_KEY, [localRecord, ...prev].slice(0, 20));
    return { alert: localRecord, mode: "local" };
}

export function loadLocalSosHistory() {
    return readLocalJson(ALERTS_STORAGE_KEY, []);
}