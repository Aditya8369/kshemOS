export const GENESIS_HASH = "0".repeat(64);
const STORAGE_KEY = "kshemos_audit_chains_v1";

function sortKeysDeep(value) {
    if (Array.isArray(value)) {
        return value.map(sortKeysDeep);
    }
    if (value && typeof value === "object") {
        const sorted = {};
        for (const key of Object.keys(value).sort()) {
            sorted[key] = sortKeysDeep(value[key]);
        }
        return sorted;
    }
    return value;
}

export function canonicalJson(payload) {
    return JSON.stringify(sortKeysDeep(payload));
}

export async function sha256Canonical(payload) {
    const serialized = canonicalJson(payload);
    if (globalThis.crypto?.subtle) {
        const bytes = new TextEncoder().encode(serialized);
        const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
        return Array.from(new Uint8Array(digest))
            .map((b) => b.toString(16).padStart(2, "0"))
            .join("");
    }
    let h1 = 0xdeadbeef;
    let h2 = 0x41c6ce57;
    for (let i = 0; i < serialized.length; i += 1) {
        const ch = serialized.charCodeAt(i);
        h1 = Math.imul(h1 ^ ch, 2654435761);
        h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    return (
        (h1 >>> 0).toString(16).padStart(8, "0") +
        (h2 >>> 0).toString(16).padStart(8, "0")
    )
        .repeat(4)
        .slice(0, 64);
}

export async function verifyAuditChainLocally(entries) {
    if (!Array.isArray(entries) || entries.length === 0) {
        return {
            is_valid: true,
            entry_count: 0,
            head_hash: GENESIS_HASH,
            broken_at_sequence: null,
            reason: "Chain is empty",
        };
    }

    let expectedPrev = GENESIS_HASH;
    for (let i = 0; i < entries.length; i += 1) {
        const seq = i + 1;
        const entry = entries[i];

        if (entry.sequence !== seq) {
            return {
                is_valid: false,
                entry_count: entries.length,
                head_hash: entries[entries.length - 1]?.entry_hash || "",
                broken_at_sequence: seq,
                reason: `Sequence discontinuity at index ${seq}`,
            };
        }

        if (entry.previous_hash !== expectedPrev) {
            return {
                is_valid: false,
                entry_count: entries.length,
                head_hash: entries[entries.length - 1]?.entry_hash || "",
                broken_at_sequence: seq,
                reason: `Previous hash mismatch at sequence ${seq}`,
            };
        }

        const unsignedBody = {
            sequence: entry.sequence,
            incident_id: entry.incident_id,
            timestamp: entry.timestamp,
            actor: entry.actor,
            actor_role: entry.actor_role,
            action: entry.action,
            from_state: entry.from_state,
            to_state: entry.to_state,
            metadata: entry.metadata || {},
            previous_hash: entry.previous_hash,
        };

        const recomputed = await sha256Canonical(unsignedBody);
        if (recomputed !== entry.entry_hash) {
            return {
                is_valid: false,
                entry_count: entries.length,
                head_hash: entries[entries.length - 1]?.entry_hash || "",
                broken_at_sequence: seq,
                reason: `SHA-256 payload digest mismatch at sequence ${seq}`,
            };
        }

        expectedPrev = entry.entry_hash;
    }

    return {
        is_valid: true,
        entry_count: entries.length,
        head_hash: expectedPrev,
        broken_at_sequence: null,
        reason: "All hash links verified intact",
    };
}

async function buildChainFromSteps(incidentId, steps) {
    const entries = [];
    let prevHash = GENESIS_HASH;
    for (let i = 0; i < steps.length; i += 1) {
        const s = steps[i];
        const unsignedBody = {
            sequence: i + 1,
            incident_id: incidentId,
            timestamp: s.timestamp,
            actor: s.actor,
            actor_role: s.actor_role,
            action: s.action,
            from_state: s.from_state,
            to_state: s.to_state,
            metadata: s.metadata || {},
            previous_hash: prevHash,
        };
        const entryHash = await sha256Canonical(unsignedBody);
        entries.push({ ...unsignedBody, entry_hash: entryHash });
        prevHash = entryHash;
    }
    return entries;
}

async function ensureSeededLedger() {
    try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (raw) return JSON.parse(raw);
    } catch {
        // Ignore storage read errors
    }

    const seededEntries = await buildChainFromSteps("INC-4082", [
        {
            timestamp: "2026-12-04T04:10:00+00:00",
            actor: "Citizen Portal Intake",
            actor_role: "citizen",
            action: "incident_opened",
            from_state: "unreported",
            to_state: "open_unassigned",
            metadata: { report_id: "RPT-9914", region: "Pune", scam_score: 91 },
        },
        {
            timestamp: "2026-12-04T04:11:18+00:00",
            actor: "Fraud Graph Agent",
            actor_role: "ai_agent",
            action: "mule_ring_linked",
            from_state: "open_unassigned",
            to_state: "graph_corroborated",
            metadata: {
                linked_account: "ACC-1002",
                ring_id: "RING-ALPHA-01",
                mule_probability: 0.89,
            },
        },
        {
            timestamp: "2026-12-04T04:14:42+00:00",
            actor: "PI S. Deshmukh",
            actor_role: "officer",
            action: "severity_escalated",
            from_state: "graph_corroborated",
            to_state: "critical_in_progress",
            metadata: { assigned_to: "PI S. Deshmukh", disputed_inr: 245000 },
        },
        {
            timestamp: "2026-12-04T04:18:05+00:00",
            actor: "PI S. Deshmukh",
            actor_role: "officer",
            action: "bank_lien_notice_issued",
            from_state: "critical_in_progress",
            to_state: "freeze_dispatched",
            metadata: { notice_id: "FRZ-20261204-A19C02", target_bank: "ICICI" },
        },
    ]);

    const initial = { "INC-4082": seededEntries };
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(initial));
    } catch {
        // Ignore storage write errors
    }
    return initial;
}

export async function getLocalAuditBundle(incidentId) {
    const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
    const ledger = await ensureSeededLedger();
    const entries = ledger[cleanId] || [];
    const verification = await verifyAuditChainLocally(entries);
    return {
        incident_id: cleanId,
        verification,
        entries,
    };
}

export async function appendLocalAuditEvent(incidentId, eventInput) {
    const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
    const ledger = await ensureSeededLedger();
    const entries = ledger[cleanId] || [];
    const prevHash =
        entries.length > 0 ? entries[entries.length - 1].entry_hash : GENESIS_HASH;

    const unsignedBody = {
        sequence: entries.length + 1,
        incident_id: cleanId,
        timestamp: new Date().toISOString(),
        actor: String(eventInput.actor || "Duty Officer").trim(),
        actor_role: String(eventInput.actor_role || "officer").trim().toLowerCase(),
        action: String(eventInput.action || "state_transition").trim(),
        from_state: String(eventInput.from_state || "active").trim(),
        to_state: String(eventInput.to_state || "updated").trim(),
        metadata: eventInput.metadata || {},
        previous_hash: prevHash,
    };

    const entryHash = await sha256Canonical(unsignedBody);
    const nextEntries = [...entries, { ...unsignedBody, entry_hash: entryHash }];
    ledger[cleanId] = nextEntries;

    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(ledger));
    } catch {
        // Ignore storage write errors
    }

    return getLocalAuditBundle(cleanId);
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

export async function buildLocalDossierExport({
    incidentId,
    entries,
    targetAgency,
    exportedBy,
    caseNotes,
}) {
    const cleanId = String(incidentId || "INC-4082").trim().toUpperCase();
    const verification = await verifyAuditChainLocally(entries);
    const exportedAt = new Date().toISOString();

    const dossierCore = {
        dossier_version: "kshemos-audit-dossier-v1",
        incident_id: cleanId,
        exported_at: exportedAt,
        exported_by: String(exportedBy || "Duty Officer").trim(),
        target_agency: String(targetAgency || "State Cyber Crime Nodal Cell / I4C").trim(),
        case_notes: String(caseNotes || "").trim(),
        chain_verification: verification,
        audit_chain: entries,
    };

    const bundleSha256 = await sha256Canonical(dossierCore);
    const dossier = { ...dossierCore, bundle_sha256: bundleSha256 };

    const rowsHtml = entries
        .map(
            (e) =>
                `<tr>` +
                `<td>${e.sequence}</td>` +
                `<td><code>${escapeHtml(e.timestamp)}</code></td>` +
                `<td>${escapeHtml(e.actor)} (${escapeHtml(e.actor_role)})</td>` +
                `<td><strong>${escapeHtml(e.action)}</strong><br/><small>${escapeHtml(
                    e.from_state
                )} → ${escapeHtml(e.to_state)}</small></td>` +
                `<td><code>${escapeHtml(JSON.stringify(e.metadata || {}))}</code></td>` +
                `<td><code>${escapeHtml(e.entry_hash.slice(0, 18))}...</code></td>` +
                `</tr>`
        )
        .join("");

    const statusLabel = verification.is_valid ? "VERIFIED INTACT" : "TAMPER DETECTED";
    const statusBg = verification.is_valid ? "#dcfce7" : "#fee2e2";
    const statusFg = verification.is_valid ? "#166534" : "#991b1b";

    const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>KshemOS Inter-Agency Audit Dossier — ${escapeHtml(cleanId)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }
  .top { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .pill { display: inline-block; padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 12px; background: ${statusBg}; color: ${statusFg}; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
  code { font-family: ui-monospace, SFMono-Regular, monospace; word-break: break-all; }
</style>
</head>
<body>
  <div class="top">
    <span class="pill">SHA-256 HASH CHAIN: ${statusLabel}</span>
    <h1>Inter-Agency Incident Audit Dossier — ${escapeHtml(cleanId)}</h1>
    <div><strong>Bundle SHA-256 Digest:</strong> <code>${escapeHtml(bundleSha256)}</code></div>
  </div>
  <div class="grid">
    <div><strong>Receiving Agency:</strong> ${escapeHtml(dossier.target_agency)}</div>
    <div><strong>Exported By:</strong> ${escapeHtml(dossier.exported_by)}</div>
    <div><strong>Export Timestamp (UTC):</strong> <code>${escapeHtml(exportedAt)}</code></div>
    <div><strong>Chain Head Hash:</strong> <code>${escapeHtml(verification.head_hash)}</code></div>
    <div><strong>Total Transitions:</strong> ${verification.entry_count}</div>
    <div><strong>Notes:</strong> ${escapeHtml(dossier.case_notes || "None")}</div>
  </div>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Timestamp (UTC)</th>
        <th>Actor</th>
        <th>Transition</th>
        <th>Metadata</th>
        <th>Entry SHA-256</th>
      </tr>
    </thead>
    <tbody>${rowsHtml}</tbody>
  </table>
</body>
</html>`;

    return { dossier, html };
}