/**
 * Content script helper to flag suspicious lookalike / punycode links on pages.
 */
const SUSPICIOUS_TLDS = [".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".icu", ".buzz"];
const PROTECTED_KEYWORDS = ["sbi", "hdfc", "icici", "axis", "npci", "uidai", "cybercrime", "paytm", "phonepe"];

const IPV4_HOST_RE = /^\d{1,3}(?:\.\d{1,3}){3}$/;

export function isSuspiciousHref(href) {
  try {
    const url = new URL(href);
    if (url.protocol !== "http:" && url.protocol !== "https:") return false;

    const host = url.hostname.toLowerCase();
    if (host.includes("xn--")) return true;

    // Detect userinfo spoofing (e.g., https://sbi.co.in@attacker.example)
    if (url.username || url.password) return true;

    // Detect raw IPv4 hostnames used with brand keywords in path/query
    if (IPV4_HOST_RE.test(host)) {
      const pathAndQuery = `${url.pathname}${url.search}`.toLowerCase();
      if (PROTECTED_KEYWORDS.some((kw) => pathAndQuery.includes(kw))) {
        return true;
      }
    }

    const hasSuspiciousTld = SUSPICIOUS_TLDS.some((tld) => host.endsWith(tld));
    const hasBrandKeyword = PROTECTED_KEYWORDS.some((kw) => host.includes(kw));
    if (hasSuspiciousTld && hasBrandKeyword) return true;

    // Detect brand keyword embedded in deep subdomain of an unrelated domain
    const labels = host.split(".");
    if (labels.length >= 4) {
      const subdomainPart = labels.slice(0, -2).join(".");
      if (PROTECTED_KEYWORDS.some((kw) => subdomainPart.includes(kw))) {
        return true;
      }
    }

    return false;
  } catch {
    return false;
  }
}

export function scanPageLinks(doc = document) {
  const flagged = [];
  for (const anchor of doc.querySelectorAll("a[href]")) {
    if (anchor.dataset?.kshemosFlagged === "true") continue;
    if (isSuspiciousHref(anchor.href)) {
      anchor.style.outline = "2px solid #ef4444";
      anchor.title = "kshemOS Warning: Possible lookalike phishing link";
      if (anchor.dataset) anchor.dataset.kshemosFlagged = "true";
      flagged.push(anchor.href);
    }
  }
  return flagged;
}
