export const IFSC_REGEX = /^[A-Z]{4}0[A-Z0-9]{6}$/;

export const BANK_PREFIX_DIRECTORY = {
    SBIN: "State Bank of India",
    ICIC: "ICICI Bank",
    HDFC: "HDFC Bank",
    UTIB: "Axis Bank",
    KKBK: "Kotak Mahindra Bank",
    PUNB: "Punjab National Bank",
    BARB: "Bank of Baroda",
    CNRB: "Canara Bank",
    UBIN: "Union Bank of India",
    IDIB: "Indian Bank",
    YESB: "Yes Bank",
    INDB: "IndusInd Bank",
    FDRL: "Federal Bank",
    PYTM: "Paytm Payments Bank",
    AIRP: "Airtel Payments Bank",
};

export function validateIfscCode(rawIfsc) {
    const cleaned = String(rawIfsc || "").trim().toUpperCase();
    const isValid = IFSC_REGEX.test(cleaned);
    const bankCode = cleaned.slice(0, 4);
    const bankName =
        BANK_PREFIX_DIRECTORY[bankCode] ||
        (bankCode ? `${bankCode} Bank` : "Unknown Bank");

    return {
        ifsc: cleaned,
        is_valid: isValid,
        bank_code: bankCode,
        bank_name: bankName,
        error: isValid
            ? null
            : "IFSC must be 11 characters: 4-letter bank code, '0', and 6 branch characters.",
    };
}

export function validateUtrNumber(rawUtr, channel = "UPI") {
    const cleaned = String(rawUtr || "").trim().toUpperCase();
    const ch = String(channel || "UPI").trim().toUpperCase();
    const isInstant = ch === "UPI" || ch === "IMPS";
    const regex = isInstant ? /^\d{12}$/ : /^[A-Z0-9]{16,22}$/i;
    const isValid = regex.test(cleaned);

    return {
        utr: cleaned,
        channel: ch,
        is_valid: isValid,
        error: isValid
            ? null
            : isInstant
                ? "12-digit numeric RRN/UTR required for UPI or IMPS."
                : "16–22 character alphanumeric UTR required for NEFT or RTGS.",
    };
}

function estimateLienWindow(elapsedMinutes, amount, channel) {
    const ch = String(channel || "UPI").trim().toUpperCase();
    let priorityTier = "POST_24H_INVESTIGATION";
    let recoveryOutlook = "Low Immediate Shadow Balance (KYC & Trail Freeze)";
    let targetFreezeSlaMin = 120;

    if (elapsedMinutes <= 60) {
        priorityTier = "GOLDEN_HOUR_P1";
        recoveryOutlook = "High (Active Layer-1 Hold Window)";
        targetFreezeSlaMin = 15;
    } else if (elapsedMinutes <= 240) {
        priorityTier = "CRITICAL_LAYER2_P2";
        recoveryOutlook = "Moderate (Multi-Hop Freeze Required)";
        targetFreezeSlaMin = 30;
    } else if (elapsedMinutes <= 1440) {
        priorityTier = "SAME_DAY_P3";
        recoveryOutlook = "Guarded (Downstream Beneficiary Trace)";
        targetFreezeSlaMin = 60;
    }

    let railAdvisory = "Standard inter-bank lien queue via 1930 CFCFRMS.";
    if ((ch === "UPI" || ch === "IMPS") && elapsedMinutes <= 90) {
        railAdvisory =
            "Instant rail: immediate CFCFRMS ticket dispatch critical before ATM/P2P cash-out.";
    } else if (ch === "RTGS" && amount >= 200000) {
        railAdvisory =
            "High-value RTGS: flag beneficiary branch nodal desk simultaneously.";
    }

    return {
        priority_tier: priorityTier,
        elapsed_minutes: Number(elapsedMinutes.toFixed(1)),
        recovery_outlook: recoveryOutlook,
        target_freeze_sla_min: targetFreezeSlaMin,
        rail_advisory: railAdvisory,
    };
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

export function renderComplaintPacketHtml(packet) {
    const rows = packet.transfers
        .map(
            (tx) =>
                `<tr>` +
                `<td>${tx.hop_order}</td>` +
                `<td><code>${escapeHtml(tx.timestamp_utc)}</code></td>` +
                `<td><code>${escapeHtml(tx.utr)}</code> (${escapeHtml(tx.channel)})</td>` +
                `<td>${escapeHtml(tx.remitter_bank)} → ${escapeHtml(
                    tx.beneficiary_bank
                )}<br/><small>A/C: <code>${escapeHtml(
                    tx.beneficiary_account
                )}</code> | IFSC: <code>${escapeHtml(
                    tx.beneficiary_ifsc
                )}</code></small></td>` +
                `<td>INR ${Number(tx.amount).toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                })}</td>` +
                `<td><strong>${escapeHtml(
                    tx.lien_window.priority_tier
                )}</strong><br/><small>${escapeHtml(
                    tx.lien_window.recovery_outlook
                )}</small></td>` +
                `</tr>`
        )
        .join("");

    const totalFormatted = Number(
        packet.summary.total_disputed_inr
    ).toLocaleString("en-IN", { minimumFractionDigits: 2 });

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>1930 / CFCFRMS Complaint Dossier — ${escapeHtml(packet.packet_id)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }
  .banner { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .tag { display: inline-block; background: #dbeafe; color: #1e40af; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 12px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
  code { font-family: ui-monospace, SFMono-Regular, monospace; }
</style>
</head>
<body>
  <div class="banner">
    <span class="tag">NCRP / 1930 CFCFRMS GOLDEN-HOUR DOSSIER</span>
    <h1>Citizen Cyber Financial Fraud Complaint Packet</h1>
    <div><strong>Packet ID:</strong> <code>${escapeHtml(
        packet.packet_id
    )}</code> • <strong>Compiled (UTC):</strong> <code>${escapeHtml(
        packet.compiled_at
    )}</code></div>
  </div>
  <div class="grid">
    <div><strong>Complainant Name:</strong> ${escapeHtml(
        packet.complainant.full_name
    )}</div>
    <div><strong>Registered Mobile:</strong> <code>${escapeHtml(
        packet.complainant.mobile
    )}</code></div>
    <div><strong>State / District:</strong> ${escapeHtml(
        packet.complainant.state
    )} / ${escapeHtml(packet.complainant.district)}</div>
    <div><strong>Fraud Category:</strong> ${escapeHtml(
        packet.incident.scam_category
    )}</div>
    <div><strong>Suspect Caller / Handle:</strong> <code>${escapeHtml(
        packet.incident.suspect_contact
    )}</code></div>
    <div><strong>Total Disputed Loss:</strong> <strong>INR ${totalFormatted}</strong></div>
    <div><strong>Earliest Transfer Age:</strong> ${packet.summary.min_elapsed_minutes
        } mins</div>
    <div><strong>Overall Lien Priority:</strong> <strong>${escapeHtml(
            packet.summary.overall_priority_tier
        )}</strong></div>
  </div>
  <h2>Incident Narrative</h2>
  <p>${escapeHtml(packet.incident.narrative)}</p>
  <h2>Chronological Disputed Transfer Schedule (${packet.summary.transfer_count
        } Transfers)</h2>
  <table>
    <thead>
      <tr>
        <th>#</th>
        <th>Transfer Time (UTC)</th>
        <th>UTR / Rail</th>
        <th>Remitter → Beneficiary</th>
        <th>Amount</th>
        <th>Lien Priority Window</th>
      </tr>
    </thead>
    <tbody>${rows}</tbody>
  </table>
</body>
</html>`;
}

export function compileComplaintPacketLocally(input) {
    const fullName = String(input.complainant_name || "").trim();
    const mobile = String(input.mobile || "").trim();
    if (!fullName || !mobile) {
        throw new Error("Complainant name and mobile number are required.");
    }

    const rawTransfers = input.transfers || [];
    if (rawTransfers.length === 0) {
        throw new Error("Add at least one disputed financial transfer.");
    }

    const now = new Date();
    const errors = [];
    const compiled = [];

    rawTransfers.forEach((tx, index) => {
        const hop = index + 1;
        const amount = Number(tx.amount);
        if (!Number.isFinite(amount) || amount <= 0) {
            errors.push(`Transfer #${hop}: amount must be greater than zero.`);
            return;
        }

        const channel = String(tx.channel || "UPI").trim().toUpperCase();
        const utrRes = validateUtrNumber(tx.utr, channel);
        const ifscRes = validateIfscCode(tx.beneficiary_ifsc);

        if (!utrRes.is_valid) errors.push(`Transfer #${hop}: ${utrRes.error}`);
        if (!ifscRes.is_valid) errors.push(`Transfer #${hop}: ${ifscRes.error}`);

        const parsedDate = tx.timestamp_utc ? new Date(tx.timestamp_utc) : now;
        const validDate = Number.isNaN(parsedDate.getTime()) ? now : parsedDate;
        const elapsedMin = Math.max(
            0,
            (now.getTime() - validDate.getTime()) / 60000
        );

        compiled.push({
            hop_order: hop,
            timestamp_utc: validDate.toISOString(),
            utr: utrRes.utr,
            utr_valid: utrRes.is_valid,
            channel,
            amount: Number(amount.toFixed(2)),
            remitter_bank: String(tx.remitter_bank || "Complainant Bank").trim(),
            beneficiary_account:
                String(tx.beneficiary_account || "").trim() || "UNKNOWN-AC",
            beneficiary_ifsc: ifscRes.ifsc,
            ifsc_valid: ifscRes.is_valid,
            beneficiary_bank: ifscRes.bank_name,
            lien_window: estimateLienWindow(elapsedMin, amount, channel),
        });
    });

    if (errors.length > 0) {
        throw new Error(errors.join(" | "));
    }

    compiled.sort((a, b) => a.timestamp_utc.localeCompare(b.timestamp_utc));
    compiled.forEach((item, idx) => {
        item.hop_order = idx + 1;
    });

    const totalDisputed = Number(
        compiled.reduce((sum, t) => sum + t.amount, 0).toFixed(2)
    );
    const minElapsed = Math.min(
        ...compiled.map((t) => t.lien_window.elapsed_minutes)
    );
    const overallPriority =
        compiled[compiled.length - 1].lien_window.priority_tier;

    const dateStamp = now.toISOString().slice(0, 10).replace(/-/g, "");
    const packetId = `NCRP-1930-${dateStamp}-${Math.random()
        .toString(16)
        .slice(2, 8)
        .toUpperCase()}`;

    const scamCategory = String(
        input.scam_category || "Digital Arrest / Fake Authority Extortion"
    ).trim();

    const packet = {
        packet_id: packetId,
        portal_target: "1930 / CFCFRMS / cybercrime.gov.in",
        compiled_at: now.toISOString(),
        complainant: {
            full_name: fullName,
            mobile,
            state: String(input.state || "Maharashtra").trim(),
            district: String(input.district || "Pune").trim(),
        },
        incident: {
            scam_category: scamCategory,
            suspect_contact: String(
                input.suspect_contact || "Unknown Caller / VPA"
            ).trim(),
            narrative:
                String(input.narrative || "").trim() ||
                `Coerced transfer of INR ${totalDisputed.toLocaleString(
                    "en-IN"
                )} reported under ${scamCategory}.`,
        },
        summary: {
            transfer_count: compiled.length,
            total_disputed_inr: totalDisputed,
            min_elapsed_minutes: Number(minElapsed.toFixed(1)),
            overall_priority_tier: overallPriority,
            beneficiary_banks: [...new Set(compiled.map((t) => t.beneficiary_bank))],
        },
        transfers: compiled,
    };

    return {
        packet,
        html: renderComplaintPacketHtml(packet),
    };
}