export const NODAL_BANK_DIRECTORY = {
    SBIN: {
        bank_name: "State Bank of India",
        nodal_desk: "SBI Cyber Fraud Nodal Cell",
        email: "nodal.officer@sbi.co.in",
        sla_hours: 4,
    },
    ICIC: {
        bank_name: "ICICI Bank Limited",
        nodal_desk: "ICICI Bank Nodal Grievance & LEA Desk",
        email: "nodal.lea@icicibank.com",
        sla_hours: 2,
    },
    HDFC: {
        bank_name: "HDFC Bank Limited",
        nodal_desk: "HDFC Bank Cyber Cell & Lien Desk",
        email: "nodalofficer.lea@hdfcbank.com",
        sla_hours: 2,
    },
    UTIB: {
        bank_name: "Axis Bank Limited",
        nodal_desk: "Axis Bank Principal Nodal Desk",
        email: "nodal.officer@axisbank.com",
        sla_hours: 3,
    },
    KKBK: {
        bank_name: "Kotak Mahindra Bank",
        nodal_desk: "Kotak Bank LEA & Fraud Hold Desk",
        email: "nodal.officer@kotak.com",
        sla_hours: 3,
    },
    PUNB: {
        bank_name: "Punjab National Bank",
        nodal_desk: "PNB Cyber Crime Nodal Office",
        email: "nodal.cyber@pnb.co.in",
        sla_hours: 4,
    },
    BARB: {
        bank_name: "Bank of Baroda",
        nodal_desk: "Bank of Baroda Principal Nodal Desk",
        email: "nodal.officer@bankofbaroda.com",
        sla_hours: 4,
    },
    CNRB: {
        bank_name: "Canara Bank",
        nodal_desk: "Canara Bank Nodal Lien Cell",
        email: "nodal.officer@canarabank.com",
        sla_hours: 4,
    },
    UBIN: {
        bank_name: "Union Bank of India",
        nodal_desk: "Union Bank Fraud & LEA Cell",
        email: "nodal.officer@unionbankofindia.bank",
        sla_hours: 4,
    },
    YESB: {
        bank_name: "Yes Bank Limited",
        nodal_desk: "Yes Bank Nodal & Cyber Cell Desk",
        email: "nodal.officer@yesbank.in",
        sla_hours: 2,
    },
    INDB: {
        bank_name: "IndusInd Bank Limited",
        nodal_desk: "IndusInd LEA Compliance Desk",
        email: "nodal.officer@indusind.com",
        sla_hours: 3,
    },
    PYTM: {
        bank_name: "Paytm Payments Bank",
        nodal_desk: "Paytm Payments Bank Nodal & Cyber Desk",
        email: "nodal.lea@paytmbank.com",
        sla_hours: 2,
    },
    AIRP: {
        bank_name: "Airtel Payments Bank",
        nodal_desk: "Airtel Payments Bank Nodal Office",
        email: "nodal.officer@airtelbank.com",
        sla_hours: 2,
    },
};

export const DEFAULT_STATUTORY_CITATIONS = [
    "Section 106, Bharatiya Nagarik Suraksha Sanhita (BNSS), 2023 (legacy Sec 102 CrPC) — Power of police officer to seize/freeze property alleged to be stolen or found under circumstances creating suspicion of commission of an offence.",
    "Section 94, BNSS, 2023 (legacy Sec 91 CrPC) — Summons to produce document, KYC, account opening form, IP logs, and linked debit trail.",
    "Section 318(4), Bharatiya Nyaya Sanhita (BNS), 2023 & Section 66D, Information Technology Act, 2000 — Cheating by personation using computer resource.",
];

export function resolveBankNodalInfo(rawIfsc) {
    const cleaned = String(rawIfsc || "").trim().toUpperCase();
    const prefix = cleaned.slice(0, 4);
    const meta = NODAL_BANK_DIRECTORY[prefix];
    if (meta) {
        return {
            ifsc: cleaned,
            is_valid_ifsc: /^[A-Z]{4}0[A-Z0-9]{6}$/.test(cleaned),
            bank_prefix: prefix,
            ...meta,
        };
    }
    return {
        ifsc: cleaned,
        is_valid_ifsc: /^[A-Z]{4}0[A-Z0-9]{6}$/.test(cleaned),
        bank_prefix: prefix || "UNKN",
        bank_name: prefix ? `${prefix} Bank (Unlisted Prefix)` : "Unknown Beneficiary Bank",
        nodal_desk: "Principal Nodal Officer / LEA Escalation Desk",
        email: "nodal.officer@bank-domain-verify.in",
        sla_hours: 4,
    };
}

function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

export function buildNodalNoticeLocally(input) {
    const validTransfers = (input.transfers || [])
        .filter((t) => Number(t.amount) > 0)
        .map((t, idx) => {
            const bank = resolveBankNodalInfo(t.beneficiary_ifsc);
            return {
                hop_order: idx + 1,
                utr: String(t.utr || "").trim().toUpperCase(),
                channel: String(t.channel || "UPI").trim().toUpperCase(),
                beneficiary_account: String(t.beneficiary_account || "").trim(),
                beneficiary_ifsc: bank.ifsc,
                bank_prefix: bank.bank_prefix,
                bank_name: bank.bank_name,
                nodal_email: bank.email,
                amount: Number(Number(t.amount).toFixed(2)),
            };
        });

    if (validTransfers.length === 0) {
        throw new Error("Add at least one valid transfer hop.");
    }

    const primaryBank = resolveBankNodalInfo(validTransfers[0].beneficiary_ifsc);
    const totalInr = validTransfers.reduce((sum, t) => sum + t.amount, 0);
    const now = new Date();
    const dateStamp = now.toISOString().slice(0, 10).replace(/-/g, "");
    const noticeId = `FRZ-BNSS-${dateStamp}-${Math.random()
        .toString(16)
        .slice(2, 8)
        .toUpperCase()}`;

    const notice = {
        notice_id: noticeId,
        generated_at: now.toISOString(),
        ncrp_ack_number: String(input.ncrp_ack_number || "PENDING-1930").trim(),
        police_station: String(input.police_station || "Cyber Crime Police Station").trim(),
        district: String(input.district || "Pune").trim(),
        state: String(input.state || "Maharashtra").trim(),
        investigating_officer: String(input.investigating_officer || "PI Cyber Cell").trim(),
        officer_contact: String(input.officer_contact || "").trim(),
        scam_category: String(input.scam_category || "Cyber Financial Fraud").trim(),
        primary_bank: primaryBank,
        statutory_citations: DEFAULT_STATUTORY_CITATIONS,
        summary: {
            transfer_count: validTransfers.length,
            total_disputed_inr: totalInr,
            unique_banks: [...new Set(validTransfers.map((t) => t.bank_name))],
        },
        transfers: validTransfers,
    };

    const plainLines = [
        `URGENT: DEBIT-FREEZE & KYC PRESERVATION NOTICE — REF: ${notice.notice_id}`,
        `DATE (UTC): ${notice.generated_at}`,
        `NCRP / 1930 ACKNOWLEDGEMENT: ${notice.ncrp_ack_number}`,
        `STATION / UNIT: ${notice.police_station} (${notice.district}, ${notice.state})`,
        `INVESTIGATING OFFICER: ${notice.investigating_officer} (${notice.officer_contact})`,
        "",
        "TO:",
        `  ${primaryBank.nodal_desk}`,
        `  ${primaryBank.bank_name} (IFSC Prefix: ${primaryBank.bank_prefix})`,
        `  Email: ${primaryBank.email}`,
        "",
        `SUBJECT: Immediate Lien / Debit Freeze on Beneficiary Account(s) — INR ${totalInr.toLocaleString("en-IN")} (${notice.scam_category})`,
        "",
        "1. STATUTORY AUTHORITY",
        ...DEFAULT_STATUTORY_CITATIONS.map((c) => `   - ${c}`),
        "",
        "2. DISPUTED TRANSFER HOPS TO FREEZE",
        ...validTransfers.map(
            (h) =>
                `   #${h.hop_order} | UTR: ${h.utr} | Rail: ${h.channel} | INR ${h.amount.toLocaleString("en-IN")} | A/C: ${h.beneficiary_account} | IFSC: ${h.beneficiary_ifsc} (${h.bank_name})`
        ),
        "",
        "3. REQUIRED ACTION FROM BANK NODAL DESK",
        "   (a) Place immediate debit-freeze / lien on the above beneficiary account(s) up to the disputed amount.",
        "   (b) Preserve and furnish complete KYC, AOF, linked mobile/email, and downstream Layer-2/3 transfer trail.",
        `   (c) Acknowledge lien reference within ${primaryBank.sla_hours} hours to ${notice.officer_contact}.`,
    ];

    const htmlRows = validTransfers
        .map(
            (h) =>
                `<tr><td>${h.hop_order}</td><td><code>${escapeHtml(h.utr)}</code></td><td>${escapeHtml(
                    h.channel
                )}</td><td><code>${escapeHtml(
                    h.beneficiary_account
                )}</code></td><td><code>${escapeHtml(
                    h.beneficiary_ifsc
                )}</code><br/><small>${escapeHtml(
                    h.bank_name
                )}</small></td><td>INR ${h.amount.toLocaleString("en-IN", {
                    minimumFractionDigits: 2,
                })}</td></tr>`
        )
        .join("");

    const html = `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Bank Nodal Debit-Freeze Notice — ${escapeHtml(notice.notice_id)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.5; }
  .head { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .badge { display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 10px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
</style>
</head>
<body>
  <div class="head">
    <span class="badge">URGENT LAW ENFORCEMENT NOTICE • DEBIT FREEZE / LIEN</span>
    <h1>Bank Nodal Officer Escalation Notice</h1>
    <div><strong>Notice Ref:</strong> <code>${escapeHtml(
        notice.notice_id
    )}</code> • <strong>NCRP / 1930 Ack:</strong> <code>${escapeHtml(
        notice.ncrp_ack_number
    )}</code></div>
  </div>
  <div class="grid">
    <div><strong>To Nodal Desk:</strong> ${escapeHtml(primaryBank.nodal_desk)}</div>
    <div><strong>Bank:</strong> ${escapeHtml(primaryBank.bank_name)}</div>
    <div><strong>Email:</strong> <code>${escapeHtml(primaryBank.email)}</code></div>
    <div><strong>Target SLA:</strong> ${primaryBank.sla_hours} Hours</div>
    <div><strong>Issuing Station:</strong> ${escapeHtml(notice.police_station)}, ${escapeHtml(notice.district)}</div>
    <div><strong>Investigating Officer:</strong> ${escapeHtml(notice.investigating_officer)} (${escapeHtml(notice.officer_contact)})</div>
  </div>
  <h2>1. Statutory Citations</h2>
  <ul>${DEFAULT_STATUTORY_CITATIONS.map((c) => `<li>${escapeHtml(c)}</li>`).join("")}</ul>
  <h2>2. Disputed Transfer Hops (${notice.summary.transfer_count}) — Total: INR ${totalInr.toLocaleString("en-IN", { minimumFractionDigits: 2 })}</h2>
  <table><thead><tr><th>#</th><th>UTR / RRN</th><th>Rail</th><th>Beneficiary A/C</th><th>IFSC / Bank</th><th>Amount</th></tr></thead><tbody>${htmlRows}</tbody></table>
</body>
</html>`;

    return {
        notice,
        plain_text: plainLines.join("\n"),
        html,
    };
}