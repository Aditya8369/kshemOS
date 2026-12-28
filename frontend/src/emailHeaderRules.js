const EMAIL_DOMAIN_REGEX = /[a-zA-Z0-9._%+-]+@([a-zA-Z0-9.-]+\.[a-zA-Z]{2,})/;
const AUTH_RESULT_REGEX =
    /\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|neutral|none|temperror|permerror|bestguesspass)\b/gi;
const IPV4_REGEX = /\b(?:\d{1,3}\.){3}\d{1,3}\b/g;

const OFFICIAL_DOMAINS = [
    "gov.in",
    "nic.in",
    "rbi.org.in",
    "sbi.co.in",
    "hdfcbank.com",
    "icicibank.com",
    "axisbank.com",
    "incometax.gov.in",
    "cybercrime.gov.in",
    "uidai.gov.in",
    "epfindia.gov.in",
    "parivahan.gov.in",
];

const FREEMAIL_DOMAINS = new Set([
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
    "protonmail.com",
    "rediffmail.com",
    "zoho.com",
    "mail.com",
]);

const AUTHORITY_DISPLAY_KEYWORDS = [
    "cbi",
    "police",
    "customs",
    "enforcement directorate",
    "income tax",
    "rbi",
    "reserve bank",
    "supreme court",
    "high court",
    "cyber cell",
    "narcotics",
    "ministry",
    "trai",
];

export const SAMPLE_EMAIL_HEADERS = [
    {
        label: "Spoofed Customs / CBI Notice (SPF/DMARC Fail)",
        raw_headers: `From: "Mumbai Cyber Cell & Customs" <legal-notice@incometax.gov.in>
Reply-To: clearance-desk99@gmail.com
Return-Path: <bounce@bulk-relay-xyz.online>
Subject: URGENT: Seized Parcel Warrant & Escrow Deposit Notice
Authentication-Results: mx.google.com; spf=fail smtp.mailfrom=bulk-relay-xyz.online; dkim=fail; dmarc=fail action=none
Received: from mail.bulk-relay-xyz.online (185.220.101.44) by mx.google.com; Sat, 26 Dec 2026 06:15:10 +0530
Received: from sender-node-02 (45.148.10.21) by mail.bulk-relay-xyz.online; Sat, 26 Dec 2026 06:14:58 +0530`,
    },
    {
        label: "Aligned Official Bank Notice (SPF/DKIM/DMARC Pass)",
        raw_headers: `From: "State Bank of India Alerts" <alerts@sbi.co.in>
Reply-To: customercare@sbi.co.in
Return-Path: <alerts@sbi.co.in>
Subject: Account Statement Ready
Authentication-Results: mx.google.com; spf=pass smtp.mailfrom=sbi.co.in; dkim=pass; dmarc=pass
Received: from mail.sbi.co.in (103.19.44.12) by mx.google.com; Sat, 26 Dec 2026 05:40:00 +0530`,
    },
];

function unfoldHeaders(rawText) {
    const headerBlock = String(rawText || "")
        .replace(/\r\n/g, "\n")
        .replace(/\r/g, "\n")
        .split("\n\n")[0];

    const unfolded = [];
    for (const line of headerBlock.split("\n")) {
        if (!line.trim()) continue;
        if ((line.startsWith(" ") || line.startsWith("\t")) && unfolded.length > 0) {
            unfolded[unfolded.length - 1] += ` ${line.trim()}`;
        } else {
            unfolded.push(line.trim());
        }
    }

    const map = {};
    for (const line of unfolded) {
        const idx = line.indexOf(":");
        if (idx === -1) continue;
        const key = line.slice(0, idx).trim().toLowerCase();
        const val = line.slice(idx + 1).trim();
        if (!map[key]) map[key] = [];
        map[key].push(val);
    }
    return map;
}

function extractDomainAndName(headerVal) {
    const raw = String(headerVal || "");
    const nameMatch = raw.match(/^"?([^"<]+)"?\s*</);
    const displayName = nameMatch ? nameMatch[1].trim() : "";
    const domMatch = raw.match(EMAIL_DOMAIN_REGEX);
    const domain = domMatch ? domMatch[1].toLowerCase() : "";
    return { displayName, domain };
}

export function analyzeEmailHeadersLocally(rawHeaders) {
    const cleaned = String(rawHeaders || "").trim();
    if (!cleaned) {
        throw new Error("Paste raw email headers or .eml content to analyze.");
    }

    const headers = unfoldHeaders(cleaned);
    if (Object.keys(headers).length === 0) {
        throw new Error("No valid RFC-5322 email headers (Key: Value) detected.");
    }

    const fromRaw = (headers.from || [""])[0];
    const replyToRaw = (headers["reply-to"] || [""])[0];
    const returnPathRaw = (headers["return-path"] || [""])[0];
    const subject = (headers.subject || [""])[0];
    const receivedList = headers.received || [];

    const authCombined = [
        ...(headers["authentication-results"] || []),
        ...(headers["received-spf"] || []),
        ...(headers["dkim-signature"] || []),
    ].join(" | ");

    const { displayName: fromName, domain: fromDomain } = extractDomainAndName(fromRaw);
    const { domain: replyToDomain } = extractDomainAndName(replyToRaw);
    const { domain: returnPathDomain } = extractDomainAndName(returnPathRaw);

    const authStatus = { spf: "none", dkim: "none", dmarc: "none" };
    for (const match of authCombined.matchAll(AUTH_RESULT_REGEX)) {
        const proto = match[1].toLowerCase();
        const status = match[2].toLowerCase();
        if (
            authStatus[proto] === "none" ||
            ["fail", "softfail", "permerror"].includes(status)
        ) {
            authStatus[proto] = status;
        }
    }

    const hops = receivedList.map((rawHop, idx) => {
        const match = rawHop.match(/from\s+([^\s]+).*?by\s+([^\s]+)/is);
        const ips = rawHop.match(IPV4_REGEX) || [];
        const datePart = rawHop.includes(";") ? rawHop.split(";").pop().trim() : "";
        return {
            hop_index: idx + 1,
            from_host: match ? match[1] : "unknown-source",
            by_host: match ? match[2] : "unknown-relay",
            source_ips: ips.slice(0, 3),
            timestamp: datePart || null,
            raw: rawHop.slice(0, 240),
        };
    });

    let riskScore = 0;
    const flags = [];

    if (["fail", "softfail", "permerror"].includes(authStatus.spf)) {
        riskScore += 28;
        flags.push({
            code: "SPF_FAILURE",
            severity: authStatus.spf === "fail" ? "critical" : "high",
            title: `SPF Authentication ${authStatus.spf.toUpperCase()}`,
            detail:
                "Sending mail server IP is not authorized to send email on behalf of the claimed sender domain.",
        });
    }

    if (["fail", "permerror"].includes(authStatus.dkim)) {
        riskScore += 25;
        flags.push({
            code: "DKIM_FAILURE",
            severity: "high",
            title: `DKIM Signature ${authStatus.dkim.toUpperCase()}`,
            detail:
                "Cryptographic message signature failed verification, indicating tampering or spoofing.",
        });
    }

    if (["fail", "permerror"].includes(authStatus.dmarc)) {
        riskScore += 32;
        flags.push({
            code: "DMARC_FAILURE",
            severity: "critical",
            title: `DMARC Alignment ${authStatus.dmarc.toUpperCase()}`,
            detail:
                "Sender domain fails policy alignment between visible From header and authenticated domain.",
        });
    }

    if (replyToDomain && fromDomain && replyToDomain !== fromDomain) {
        riskScore += 26;
        flags.push({
            code: "REPLY_TO_MISMATCH",
            severity: "high",
            title: `Reply-To Hijack Mismatch (${fromDomain} → ${replyToDomain})`,
            detail:
                "Replies are silently redirected to a completely different domain than the visible From address.",
        });
    }

    if (returnPathDomain && fromDomain && returnPathDomain !== fromDomain) {
        riskScore += 20;
        flags.push({
            code: "RETURN_PATH_MISMATCH",
            severity: "medium",
            title: `Return-Path Bounce Mismatch (${fromDomain} → ${returnPathDomain})`,
            detail: "Envelope sender domain differs from the visible From domain.",
        });
    }

    const lowerName = fromName.toLowerCase();
    const claimsAuthority = AUTHORITY_DISPLAY_KEYWORDS.some((kw) =>
        lowerName.includes(kw)
    );
    const isFreemail = FREEMAIL_DOMAINS.has(fromDomain);
    const isOfficial = OFFICIAL_DOMAINS.some(
        (dom) => fromDomain === dom || fromDomain.endsWith(`.${dom}`)
    );

    if (claimsAuthority && isFreemail) {
        riskScore += 35;
        flags.push({
            code: "AUTHORITY_ON_FREEMAIL",
            severity: "critical",
            title: "Government / Police Display Name Using Free Email Provider",
            detail: `Display name '${fromName}' claims official authority but originates from freemail domain '${fromDomain}'.`,
        });
    } else if (claimsAuthority && !isOfficial && fromDomain) {
        riskScore += 25;
        flags.push({
            code: "UNVERIFIED_AUTHORITY_DOMAIN",
            severity: "high",
            title: "Unverified Domain Claiming Official Agency",
            detail: `Domain '${fromDomain}' is not an official .gov.in/.nic.in or known bank domain.`,
        });
    }

    const clampedScore = Math.min(100, riskScore);
    let verdict = "aligned_or_low_risk";
    let recommendation =
        "No major header spoofing indicators detected. Always verify urgent financial or legal demands independently.";

    if (clampedScore >= 65) {
        verdict = "spoofed_impersonation";
        recommendation =
            "HIGH-CONFIDENCE SPOOFED EMAIL. Do not reply, download attachments, or click links. Preserve raw .eml for cyber-cell evidence.";
    } else if (clampedScore >= 30) {
        verdict = "suspicious_unaligned";
        recommendation =
            "Authentication or routing mismatches detected. Verify independently via the organization's official portal.";
    }

    return {
        impersonation_score: clampedScore,
        verdict,
        recommendation,
        summary: {
            subject: subject || "(No Subject)",
            from_raw: fromRaw || "Missing",
            from_display_name: fromName || null,
            from_domain: fromDomain || null,
            reply_to_domain: replyToDomain || null,
            return_path_domain: returnPathDomain || null,
            hop_count: hops.length,
        },
        auth_results: authStatus,
        received_hops: hops,
        flags,
    };
}