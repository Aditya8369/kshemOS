/**
 * Content script helper to flag suspicious lookalike / punycode links on pages.
 */
const SUSPICIOUS_TLDS = [".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".icu", ".buzz"];
const PROTECTED_KEYWORDS = ["sbi", "hdfc", "icici", "axis", "npci", "uidai", "cybercrime", "paytm", "phonepe"];
const OFFICIAL_DOMAINS = [
  "onlinesbi.sbi",
  "sbi.co.in",
  "hdfcbank.com",
  "icicibank.com",
  "axisbank.com",
  "npci.org.in",
  "uidai.gov.in",
  "cybercrime.gov.in",
  "paytm.com",
  "phonepe.com",
];
const REDIRECT_PARAMS = ["redirect", "url", "target", "next", "dest", "continue", "return"];

function isValidIpv4(host) {
  const parts = String(host).split(".");
  if (parts.length !== 4) return false;
  return parts.every((p) => {
    if (!/^\d{1,3}$/.test(p)) return false;
    const num = Number(p);
    return num >= 0 && num <= 255;
  });
}

function isOfficialDomain(host) {
  return OFFICIAL_DOMAINS.some((domain) => host === domain || host.endsWith(`.${domain}`));
}

function normalizeHomoglyphSkeleton(label) {
  return String(label)
    .toLowerCase()
    .replace(/rn/g, "m")
    .replace(/vv/g, "w")
    .replace(/0/g, "o")
    .replace(/[1|!]/g, "l")
    .replace(/3/g, "e")
    .replace(/5/g, "s")
    .replace(/@/g, "a");
}

function detectHomoglyphBrand(host) {
  const labels = host.split(".");
  for (const rawLabel of labels.slice(0, -1)) {
    const tokens = rawLabel.split(/[^a-z0-9]+/i).filter(Boolean);
    for (const token of tokens) {
      const lower = token.toLowerCase();
      const skeleton = normalizeHomoglyphSkeleton(lower);
      for (const kw of PROTECTED_KEYWORDS) {
        if (lower !== kw && skeleton === kw) {
          return kw;
        }
        // Check exact brand prefix/suffix in a lookalike hyphenated host (e.g., paytm-help.org)
        if (tokens.length >= 2 && (lower === kw || skeleton === kw)) {
          return kw;
        }
      }
    }
  }
  return null;
}

function extractRedirectTarget(url) {
  for (const param of REDIRECT_PARAMS) {
    const raw = url.searchParams.get(param);
    if (!raw) continue;
    try {
      const decoded = decodeURIComponent(raw).trim();
      if (/^https?:\/\//i.test(decoded)) {
        return decoded;
      }
    } catch {
      if (/^https?:\/\//i.test(raw.trim())) {
        return raw.trim();
      }
    }
  }
  return null;
}

function severityFromScore(score) {
  if (score >= 70) return "high";
  if (score >= 35) return "medium";
  if (score > 0) return "low";
  return "none";
}

function analyzeSingleHref(href, depth = 0) {
  const result = {
    suspicious: false,
    score: 0,
    severity: "none",
    reasons: [],
    unwrappedTarget: null,
  };

  let url;
  try {
    url = new URL(href);
  } catch {
    return result;
  }

  if (url.protocol !== "http:" && url.protocol !== "https:") {
    return result;
  }

  const host = url.hostname.toLowerCase();
  let score = 0;

  // Check single-hop redirect wrappers safely offline
  if (depth === 0) {
    const target = extractRedirectTarget(url);
    if (target) {
      result.unwrappedTarget = target;
      const nested = analyzeSingleHref(target, 1);
      if (nested.suspicious) {
        score += Math.max(40, nested.score);
        result.reasons.push("suspicious_redirect_target");
        for (const r of nested.reasons) {
          if (!result.reasons.includes(r)) result.reasons.push(r);
        }
      }
    }
  }

  if (url.username || url.password) {
    score += 75;
    result.reasons.push("userinfo_spoofing");
  }

  if (host.includes("xn--")) {
    score += 80;
    result.reasons.push("punycode_homograph");
  }

  if (isValidIpv4(host)) {
    const pathAndQuery = `${url.pathname}${url.search}`.toLowerCase();
    if (PROTECTED_KEYWORDS.some((kw) => pathAndQuery.includes(kw))) {
      score += 70;
      result.reasons.push("raw_ipv4_brand_lure");
    }
  }

  if (!isOfficialDomain(host)) {
    const hasSuspiciousTld = SUSPICIOUS_TLDS.some((tld) => host.endsWith(tld));
    const hasBrandKeyword = PROTECTED_KEYWORDS.some((kw) => host.includes(kw));
    if (hasSuspiciousTld && hasBrandKeyword) {
      score += 70;
      result.reasons.push("suspicious_tld_brand_keyword");
    }

    const labels = host.split(".");
    if (labels.length >= 4) {
      const subdomainPart = labels.slice(0, -2).join(".");
      if (PROTECTED_KEYWORDS.some((kw) => subdomainPart.includes(kw))) {
        score += 65;
        result.reasons.push("deep_subdomain_spoofing");
      }
    }

    const homoglyphBrand = detectHomoglyphBrand(host);
    if (homoglyphBrand) {
      score += 55;
      result.reasons.push(`lookalike_brand:${homoglyphBrand}`);
    }
  }

  const clampedScore = Math.min(100, Math.max(0, score));
  result.score = clampedScore;
  result.suspicious = clampedScore >= 35;
  result.severity = severityFromScore(clampedScore);
  return result;
}

export function analyzeHref(href) {
  return analyzeSingleHref(href, 0);
}

export function isSuspiciousHref(href) {
  return analyzeHref(href).suspicious;
}

export function scanPageLinks(doc = document) {
  const flagged = [];
  for (const anchor of doc.querySelectorAll("a[href]")) {
    if (anchor.dataset?.kshemosFlagged === "true") continue;
    const analysis = analyzeHref(anchor.href);
    if (analysis.suspicious) {
      anchor.style.outline = "2px solid #ef4444";
      anchor.title = `kshemOS Warning (${analysis.severity}): ${analysis.reasons.join(", ")}`;
      if (anchor.dataset) {
        anchor.dataset.kshemosFlagged = "true";
        anchor.dataset.kshemosScore = String(analysis.score);
        anchor.dataset.kshemosReasons = analysis.reasons.join(",");
      }
      flagged.push(anchor.href);
    }
  }
  return flagged;
}
