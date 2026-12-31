const RBI_COR_REGEX = /\b[A-Z]\.?-?\d{2}\.\d{5}\b/;

const VERIFIED_REGULATED_LENDERS = {
    "bajaj finserv": { legal_name: "Bajaj Finance Limited", type: "NBFC-ICC", portal: "https://www.bajajfinserv.in" },
    "bajaj finance": { legal_name: "Bajaj Finance Limited", type: "NBFC-ICC", portal: "https://www.bajajfinserv.in" },
    kreditbee: { legal_name: "Krazybee Services Pvt Ltd", type: "NBFC", portal: "https://www.kreditbee.in" },
    navi: { legal_name: "Navi Finserv Limited", type: "NBFC", portal: "https://www.navi.com" },
    moneytap: { legal_name: "Tapstart Capital / Partner NBFCs", type: "LSP", portal: "https://www.moneytap.com" },
    cashe: { legal_name: "Bhanix Finance and Investment Ltd", type: "NBFC", portal: "https://www.cashe.co.in" },
    paytm: { legal_name: "Paytm Lending (Partner NBFCs)", type: "LSP", portal: "https://paytm.com" },
    "tata capital": { legal_name: "Tata Capital Limited", type: "NBFC", portal: "https://www.tatacapital.com" },
    hdfc: { legal_name: "HDFC Bank Limited", type: "Scheduled Commercial Bank", portal: "https://www.hdfcbank.com" },
    icici: { legal_name: "ICICI Bank Limited", type: "Scheduled Commercial Bank", portal: "https://www.icicibank.com" },
    sbi: { legal_name: "State Bank of India", type: "Public Sector Bank", portal: "https://www.sbi.co.in" },
    axis: { legal_name: "Axis Bank Limited", type: "Scheduled Commercial Bank", portal: "https://www.axisbank.com" },
};

const OFFENCE_PROVISION_RULES = [
    {
        code: "MORPHED_OBSCENE_EXTORTION",
        severity: "critical",
        weight: 40,
        title: "Threat to Share Morphed / Obscene Images",
        statutes: [
            "IT Act Sec 66E (Privacy Violation)",
            "IT Act Sec 67 / 67A (Obscene Material)",
            "BNS Sec 308 (Extortion)",
        ],
        keywords: [
            "morph",
            "nude",
            "edit photo",
            "obscene",
            "viral photo",
            "expose photo",
            "gallery access",
            "send to contacts",
        ],
    },
    {
        code: "CONTACT_LIST_SHAMING",
        severity: "critical",
        weight: 35,
        title: "Unauthorized Contact-List Scraping & Public Shaming",
        statutes: [
            "IT Act Sec 43A / 66 (Unauthorized Data Access)",
            "BNS Sec 356 (Defamation)",
            "RBI Digital Lending Directions (Sep 2022)",
        ],
        keywords: [
            "all contacts",
            "whatsapp group",
            "call your family",
            "message your boss",
            "defame",
            "shame",
            "parents number",
            "contact list",
        ],
    },
    {
        code: "CRIMINAL_INTIMIDATION_THREAT",
        severity: "high",
        weight: 28,
        title: "Criminal Intimidation & Physical / Legal Threat",
        statutes: [
            "BNS Sec 351 (Criminal Intimidation)",
            "IPC Sec 506 (Legacy Ref)",
            "RBI Fair Practices Code",
        ],
        keywords: [
            "come to your house",
            "break legs",
            "kill",
            "police warrant",
            "arrest today",
            "fake fir",
            "send goons",
            "destroy your life",
        ],
    },
    {
        code: "PREDATORY_INTEREST_AND_TENURE",
        severity: "high",
        weight: 24,
        title: "Predatory 7-Day Tenure / Hidden Processing Deduction",
        statutes: [
            "RBI Digital Lending Guidelines (Mandatory KFS)",
            "BNS Sec 318 (Cheating)",
        ],
        keywords: [
            "7 day loan",
            "7-day",
            "repay in 7 days",
            "deducted 40%",
            "processing fee 30%",
            "late fee 500 per hour",
            "100% penalty",
        ],
    },
    {
        code: "COERCIVE_UPI_RECOVERY",
        severity: "high",
        weight: 22,
        title: "Personal UPI / Non-Escrow Repayment Demand",
        statutes: ["RBI Digital Lending Directions (Direct Bank-to-RE Repayment)"],
        keywords: [
            "pay to personal upi",
            "send screenshot on whatsapp",
            "paytm personal",
            "no receipt",
            "clear immediately or else",
        ],
    },
];

export const SAMPLE_LOAN_CASES = [
    {
        label: "7-Day App Photo Extortion Threat",
        app_or_lender_name: "QuickRupee Instant Cash",
        message_text:
            "You have 7-day loan overdue. Clear immediately or else we will morph your gallery access photo into nude image and send to contacts, call your family and message your boss. Pay to personal UPI quickrupee99@ybl and send screenshot on WhatsApp.",
        recovery_contact: "+92-301-8891204 / quickrupee99@ybl",
        claimed_rbi_cor: "",
        disputed_amount_inr: 12500,
    },
    {
        label: "Standard Regulated EMI Reminder",
        app_or_lender_name: "Bajaj Finance Limited",
        message_text:
            "Gentle reminder: Your monthly EMI of Rs 4,500 is due on the 5th via registered NACH mandate. View your Key Fact Statement in the official portal.",
        recovery_contact: "VM-BAJAJF-S",
        claimed_rbi_cor: "B-13.01234",
        disputed_amount_inr: 4500,
    },
];

function escapeHtml(val) {
    return String(val ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
}

function renderEscalationHtml(report) {
    const rows = report.offence_findings.length
        ? report.offence_findings
            .map(
                (f) =>
                    `<tr><td><strong>${escapeHtml(f.title)}</strong></td><td>${escapeHtml(
                        f.severity.toUpperCase()
                    )}</td><td>${escapeHtml(f.statutes.join(", "))}</td><td>${escapeHtml(
                        f.matched_keywords.join(", ")
                    )}</td></tr>`
            )
            .join("")
        : "<tr><td colspan='4'>No explicit harassment phrases matched.</td></tr>";

    return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>RBI Sachet / 1930 Escalation Brief — ${escapeHtml(report.brief_id)}</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }
  .head { border-bottom: 2px solid #0f172a; padding-bottom: 14px; margin-bottom: 18px; }
  .tag { display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }
  .grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 14px; margin-bottom: 18px; font-size: 13px; }
  table { width: 100%; border-collapse: collapse; font-size: 12px; margin-top: 10px; }
  th, td { border: 1px solid #cbd5e1; padding: 8px; text-align: left; vertical-align: top; }
  th { background: #f1f5f9; }
</style>
</head>
<body>
  <div class="head">
    <span class="tag">RBI SACHET / NCRP 1930 ESCALATION BRIEF</span>
    <h1>Illegal Digital Lending & Recovery Harassment Dossier</h1>
    <div><strong>Brief ID:</strong> <code>${escapeHtml(report.brief_id)}</code> • <strong>Compiled (UTC):</strong> <code>${escapeHtml(report.compiled_at)}</code></div>
  </div>
  <div class="grid">
    <div><strong>Claimed App / Lender:</strong> ${escapeHtml(report.app_or_lender_name)}</div>
    <div><strong>RBI Registry Status:</strong> <strong>${escapeHtml(report.lender_status.replace(/_/g, " ").toUpperCase())}</strong></div>
    <div><strong>Risk Score:</strong> <strong>${report.risk_score}/100 (${escapeHtml(report.risk_band.toUpperCase())})</strong></div>
    <div><strong>Disputed Amount:</strong> INR ${Number(report.disputed_amount_inr).toLocaleString("en-IN")}</div>
    <div><strong>Harassment Contact / UPI:</strong> <code>${escapeHtml(report.recovery_contact)}</code></div>
    <div><strong>Mapped Clauses:</strong> ${report.applicable_statutes.length}</div>
  </div>
  <h2>Submitted Evidence Excerpt</h2>
  <p>${escapeHtml(report.message_text)}</p>
  <h2>Mapped IT Act / BNS / RBI Violations</h2>
  <table><thead><tr><th>Violation</th><th>Severity</th><th>Statutory Provisions</th><th>Matched Terms</th></tr></thead><tbody>${rows}</tbody></table>
</body>
</html>`;
}

export function auditLoanHarassmentLocally({
    appOrLenderName = "",
    messageText = "",
    recoveryContact = "",
    claimedRbiCor = "",
    disputedAmountInr = 0,
}) {
    const cleanName = String(appOrLenderName || "").trim();
    const cleanMsg = String(messageText || "").trim();
    if (!cleanName && !cleanMsg) {
        throw new Error("Provide a loan app/lender name or recovery message text.");
    }

    const lowerName = cleanName.toLowerCase();
    const lowerMsg = cleanMsg.toLowerCase();

    let matchedLender = null;
    for (const [key, meta] of Object.entries(VERIFIED_REGULATED_LENDERS)) {
        if (lowerName.includes(key)) {
            matchedLender = meta;
            break;
        }
    }

    const hasValidCor = RBI_COR_REGEX.test(
        String(claimedRbiCor || "").trim().toUpperCase()
    );

    let riskScore = 0;
    let lenderStatus = "unverified_likely_unlicensed";
    let lenderNote =
        "Name does not match known RBI-regulated lenders and no valid CoR was supplied. High probability of an unlicensed/cloned loan app.";

    if (matchedLender) {
        lenderStatus = "known_regulated_pattern";
        lenderNote = `Matches '${matchedLender.legal_name}' (${matchedLender.type}). If abusive messages persist, verify app authenticity and file on RBI CMS.`;
    } else if (hasValidCor) {
        lenderStatus = "cor_format_unverified";
        riskScore += 18;
        lenderNote =
            "CoR number matches format syntax only. Cross-check against the official RBI NBFC register before paying.";
    } else {
        riskScore += 28;
    }

    const offenceFindings = [];
    const statuteSet = new Set();

    for (const rule of OFFENCE_PROVISION_RULES) {
        const hits = [
            ...new Set(rule.keywords.filter((kw) => lowerMsg.includes(kw))),
        ].sort();
        if (hits.length > 0) {
            riskScore += rule.weight;
            rule.statutes.forEach((s) => statuteSet.add(s));
            offenceFindings.push({
                code: rule.code,
                severity: rule.severity,
                title: rule.title,
                statutes: rule.statutes,
                matched_keywords: hits,
            });
        }
    }

    const clampedScore = Math.min(100, riskScore);
    let riskBand = "low";
    let recommendation =
        "No overt criminal harassment cues matched. Keep loan agreements and repayment receipts documented.";

    if (clampedScore >= 70) {
        riskBand = "critical";
        recommendation =
            "Do NOT pay extortion demands or uninstall the app before saving screenshots, APK info, and UPI IDs. File immediately on 1930 / cybercrime.gov.in and RBI Sachet.";
    } else if (clampedScore >= 40) {
        riskBand = "high";
        recommendation =
            "Strong indicators of illegal recovery harassment. Revoke app permissions (Contacts, Storage, SMS) and escalate via RBI Sachet.";
    } else if (clampedScore >= 20) {
        riskBand = "medium";
        recommendation =
            "Verify the lender's NBFC registration and demand a Key Fact Statement (KFS) before making any payment.";
    }

    const now = new Date();
    const briefId = `SACHET-${now
        .toISOString()
        .slice(0, 10)
        .replace(/-/g, "")}-${Math.random().toString(16).slice(2, 8).toUpperCase()}`;

    const report = {
        brief_id: briefId,
        compiled_at: now.toISOString(),
        app_or_lender_name: cleanName || "Unspecified Loan App",
        lender_status: lenderStatus,
        lender_note: lenderNote,
        regulated_match: matchedLender,
        claimed_rbi_cor: String(claimedRbiCor || "").trim().toUpperCase() || null,
        recovery_contact: String(
            recoveryContact || "Unknown Caller / WhatsApp"
        ).trim(),
        disputed_amount_inr: Math.max(0, Number(disputedAmountInr) || 0),
        message_text: cleanMsg,
        risk_score: clampedScore,
        risk_band: riskBand,
        recommendation,
        applicable_statutes: [...statuteSet].sort(),
        offence_findings: offenceFindings,
    };

    return {
        report,
        html: renderEscalationHtml(report),
    };
}