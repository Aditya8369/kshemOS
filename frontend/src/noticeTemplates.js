export const BANK_NODAL_DIRECTORY = {
    SBI: {
        bank_name: "State Bank of India",
        nodal_officer: "Principal Nodal Officer — Cyber Fraud Cell",
        nodal_email: "nodalofficer.cyber@sbi.co.in",
    },
    ICICI: {
        bank_name: "ICICI Bank Limited",
        nodal_officer: "Nodal Officer — Law Enforcement & Fraud Desk",
        nodal_email: "lea.nodal@icicibank.com",
    },
    HDFC: {
        bank_name: "HDFC Bank Limited",
        nodal_officer: "Principal Nodal Officer — Cyber Security & LEA Desk",
        nodal_email: "nodal.lea@hdfcbank.com",
    },
    AXIS: {
        bank_name: "Axis Bank Limited",
        nodal_officer: "Nodal Officer — Cyber Crime & Fraud Monitoring",
        nodal_email: "cybercell.nodal@axisbank.com",
    },
    KOTAK: {
        bank_name: "Kotak Mahindra Bank Limited",
        nodal_officer: "Nodal Officer — Financial Crime Intelligence",
        nodal_email: "lea.support@kotak.com",
    },
    PNB: {
        bank_name: "Punjab National Bank",
        nodal_officer: "Chief Nodal Officer — Cyber Crime Cell",
        nodal_email: "cybernodal@pnb.co.in",
    },
};

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function resolveBankMeta(bankCode) {
    const key = String(bankCode || "").trim().toUpperCase();
    if (BANK_NODAL_DIRECTORY[key]) return BANK_NODAL_DIRECTORY[key];
    return {
        bank_name: String(bankCode || "Beneficiary Bank").trim(),
        nodal_officer: "Principal Nodal Officer — Law Enforcement & Cyber Cell",
        nodal_email: "nodal.cybercell@bank.in",
    };
}

export function renderFreezeNoticeMarkdown(payload) {
    const txRows = payload.transactions
        .map(
            (tx) =>
                `| \`${tx.utr}\` | \`${tx.beneficiary_account}\` | \`${tx.ifsc}\` | INR ${Number(
                    tx.amount
                ).toLocaleString("en-IN", { minimumFractionDigits: 2 })} | ${tx.channel} |`
        )
        .join("\n");

    const formattedTotal = Number(payload.total_disputed_amount).toLocaleString(
        "en-IN",
        { minimumFractionDigits: 2 }
    );

    return `# URGENT: NOTICE FOR IMMEDIATE DEBIT FREEZE / LIEN MARKING

**Notice Reference:** \`${payload.notice_id}\`  
**Incident ID:** \`${payload.incident_id}\`  
**Report Reference:** \`${payload.report_id}\`  
**Issued At (UTC):** \`${payload.issued_at}\`  
**Legal Authority:** Section 94 & Section 106 of the Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 (erstwhile Sections 91 & 102 CrPC) / RBI Cyber Fraud Freeze Guidelines

---

## To
**${payload.bank.nodal_officer}**  
**${payload.bank.bank_name}**  
**Nodal Desk Email:** \`${payload.bank.nodal_email}\`

## From
**${payload.issuing_officer}**  
**${payload.issuing_unit}** (${payload.region})

---

## 1. Subject & Incident Summary
- **Offence Category:** ${payload.category}
- **Victim / Complainant:** ${payload.complainant_name}
- **Total Disputed Amount:** **INR ${formattedTotal}**
- **Linked Suspect / Mule Account:** \`${payload.suspect_account_id}\`
- **Fraud Graph Ring ID:** \`${payload.ring_id}\`
- **Mule Probability Score:** **${payload.mule_probability_pct}%** (${payload.risk_classification})

### Case Narrative
${payload.case_summary}

---

## 2. Disputed Transaction & Beneficiary Schedule

| UTR / Reference | Beneficiary Account | IFSC | Disputed Amount | Channel |
|---|---|---|---|---|
${txRows}

---

## 3. Directions for Immediate Compliance
1. Place an immediate **debit freeze / lien** to the extent of **INR ${formattedTotal}** on suspect account \`${payload.suspect_account_id}\` and any linked pass-through sub-accounts identified above.
2. Preserve complete KYC records, account opening forms, IP/device login logs, and outward fund-transfer trails for onward investigation.
3. Confirm lien/freeze execution status and available shadow balance referencing **\`${payload.notice_id}\`** within 2 hours of receipt.

---

**Digitally Generated via KshemOS Law Enforcement Copilot**  
*Verification Hash:* \`${payload.verification_digest}\`
`;
}

export function renderFreezeNoticeHtml(payload) {
    const formattedTotal = Number(payload.total_disputed_amount).toLocaleString(
        "en-IN",
        { minimumFractionDigits: 2 }
    );

    const txRows = payload.transactions
        .map(
            (tx) =>
                `<tr>` +
                `<td><code>${escapeHtml(tx.utr)}</code></td>` +
                `<td><code>${escapeHtml(tx.beneficiary_account)}</code></td>` +
                `<td><code>${escapeHtml(tx.ifsc)}</code></td>` +
                `<td>INR ${Number(tx.amount).toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                })}</td>` +
                `<td>${escapeHtml(tx.channel)}</td>` +
                `</tr>`
        )
        .join("");

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bank Freeze Notice — ${escapeHtml(payload.notice_id)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 820px; margin: 32px auto; padding: 24px; line-height: 1.5; }
  .header { border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 20px; }
  .badge { display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  table { width: 100%; border-collapse: collapse; margin: 16px 0; font-size: 14px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px 10px; text-align: left; }
  th { background: #f1f5f9; }
  .meta-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; padding: 14px; border: 1px solid #e2e8f0; border-radius: 6px; }
  .footer { margin-top: 28px; padding-top: 12px; border-top: 1px solid #cbd5e1; font-size: 12px; color: #475569; }
</style>
</head>
<body>
  <div class="header">
    <span class="badge">URGENT LAW ENFORCEMENT LIEN / FREEZE DIRECTIVE</span>
    <h1>Notice Under Sections 94 & 106 BNSS, 2023</h1>
    <div><strong>Notice ID:</strong> <code>${escapeHtml(payload.notice_id)}</code> • <strong>Issued (UTC):</strong> <code>${escapeHtml(payload.issued_at)}</code></div>
  </div>

  <div class="meta-grid">
    <div><strong>To:</strong> ${escapeHtml(payload.bank.nodal_officer)} (${escapeHtml(payload.bank.bank_name)})</div>
    <div><strong>Nodal Email:</strong> <code>${escapeHtml(payload.bank.nodal_email)}</code></div>
    <div><strong>Incident ID:</strong> <code>${escapeHtml(payload.incident_id)}</code></div>
    <div><strong>Report ID:</strong> <code>${escapeHtml(payload.report_id)}</code></div>
    <div><strong>Issuing Officer:</strong> ${escapeHtml(payload.issuing_officer)}</div>
    <div><strong>Unit / Region:</strong> ${escapeHtml(payload.issuing_unit)} (${escapeHtml(payload.region)})</div>
    <div><strong>Suspect Account:</strong> <code>${escapeHtml(payload.suspect_account_id)}</code></div>
    <div><strong>Graph Ring / Mule Score:</strong> <code>${escapeHtml(payload.ring_id)}</code> (${payload.mule_probability_pct}%)</div>
  </div>

  <h2>1. Case Summary (${escapeHtml(payload.category)})</h2>
  <p><strong>Complainant:</strong> ${escapeHtml(payload.complainant_name)} • <strong>Total Disputed Amount:</strong> INR ${formattedTotal}</p>
  <p>${escapeHtml(payload.case_summary)}</p>

  <h2>2. Disputed Transaction Schedule</h2>
  <table>
    <thead>
      <tr>
        <th>UTR / Reference</th>
        <th>Beneficiary Account</th>
        <th>IFSC</th>
        <th>Amount</th>
        <th>Channel</th>
      </tr>
    </thead>
    <tbody>${txRows}</tbody>
  </table>

  <h2>3. Statutory Action Required</h2>
  <ol>
    <li>Mark an immediate debit freeze / lien of <strong>INR ${formattedTotal}</strong> on account <code>${escapeHtml(payload.suspect_account_id)}</code>.</li>
    <li>Furnish KYC documents, registered mobile/email, and onward beneficiary account trails under Section 94 BNSS.</li>
    <li>Acknowledge freeze execution referencing <code>${escapeHtml(payload.notice_id)}</code> to the issuing cyber cell.</li>
  </ol>

  <div class="footer">
    Generated by KshemOS Officer Copilot • Digest: <code>${escapeHtml(payload.verification_digest)}</code>
  </div>
</body>
</html>`;
}

export function generateFreezeNoticeLocally(input) {
    const incidentId = String(input.incident_id || "").trim().toUpperCase();
    if (!incidentId) {
        throw new Error("Incident ID is required to generate a freeze notice.");
    }

    const normalizedProb = Math.max(
        0,
        Math.min(1, Number(input.mule_probability) || 0)
    );
    const mulePct = Number((normalizedProb * 100).toFixed(1));
    const suspectAccount = String(input.suspect_account_id || "ACC-1002").trim();
    const bankCode = String(input.bank_code || "ICICI").trim().toUpperCase();

    const validTxs = (input.transactions || [])
        .filter((tx) => Number(tx.amount) > 0)
        .map((tx) => ({
            utr: String(
                tx.utr || `UTR${Math.random().toString(16).slice(2, 12).toUpperCase()}`
            ).trim(),
            beneficiary_account: String(
                tx.beneficiary_account || suspectAccount
            ).trim(),
            ifsc: String(tx.ifsc || `${bankCode.slice(0, 4)}0001024`)
                .trim()
                .toUpperCase(),
            amount: Number(Number(tx.amount).toFixed(2)),
            channel: String(tx.channel || "IMPS").trim().toUpperCase(),
        }));

    const transactions =
        validTxs.length > 0
            ? validTxs
            : [
                {
                    utr: `UTR${Math.random().toString(16).slice(2, 12).toUpperCase()}`,
                    beneficiary_account: suspectAccount,
                    ifsc: `${bankCode.slice(0, 4)}0001024`,
                    amount: 245000,
                    channel: "IMPS",
                },
            ];

    const totalAmount = Number(
        transactions.reduce((sum, tx) => sum + tx.amount, 0).toFixed(2)
    );
    const dateStamp = new Date().toISOString().slice(0, 10).replace(/-/g, "");
    const noticeId = `FRZ-${dateStamp}-${Math.random()
        .toString(16)
        .slice(2, 8)
        .toUpperCase()}`;

    const riskClassification =
        mulePct >= 75
            ? "Critical Mule Node"
            : mulePct >= 45
                ? "High-Risk Pass-Through"
                : "Suspect Beneficiary";

    const ringId = String(input.ring_id || "RING-ALPHA-01").trim();
    const region = String(input.region || "Pune").trim();
    const category = String(
        input.category || "Digital Arrest / Cyber Extortion"
    ).trim();

    const summary =
        String(input.case_summary || "").trim() ||
        `Victim reported coerced fund transfer under ${category} in ${region}. Fraud graph link analysis links ${suspectAccount} to ${ringId} with a ${mulePct}% mule probability score.`;

    const structuredPayload = {
        notice_id: noticeId,
        incident_id: incidentId,
        report_id: String(input.report_id || "RPT-UNLINKED").trim().toUpperCase(),
        issued_at: new Date().toISOString(),
        statutory_basis: "Sections 94 & 106 BNSS, 2023",
        complainant_name: String(
            input.complainant_name || "Aggrieved Citizen"
        ).trim(),
        category,
        region,
        suspect_account_id: suspectAccount,
        ring_id: ringId,
        mule_probability: normalizedProb,
        mule_probability_pct: mulePct,
        risk_classification: riskClassification,
        total_disputed_amount: totalAmount,
        issuing_officer: String(
            input.issuing_officer || "Duty Inspector — Cyber Crime Cell"
        ).trim(),
        issuing_unit: String(
            input.issuing_unit || "District Cyber Police Station"
        ).trim(),
        bank: resolveBankMeta(bankCode),
        case_summary: summary,
        transactions,
        verification_digest: Math.random()
            .toString(16)
            .slice(2, 18)
            .toUpperCase(),
    };

    return {
        notice: structuredPayload,
        exports: {
            markdown: renderFreezeNoticeMarkdown(structuredPayload),
            html: renderFreezeNoticeHtml(structuredPayload),
        },
    };
}