/**
 * Content script helper to flag suspicious lookalike / punycode links on pages.
 */
const SUSPICIOUS_TLDS = [".tk", ".ml", ".ga", ".cf", ".gq", ".xyz", ".top", ".icu", ".buzz"];
const PROTECTED_KEYWORDS = ["sbi", "hdfc", "icici", "axis", "npci", "uidai", "cybercrime", "paytm", "phonepe"];

export function isSuspiciousHref(href) {
  try {
    const url = new URL(href);
    const host = url.hostname.toLowerCase();
    if (host.includes("xn--")) return true;
    const hasSuspiciousTld = SUSPICIOUS_TLDS.some((tld) => host.endsWith(tld));
    const hasBrandKeyword = PROTECTED_KEYWORDS.some((kw) => host.includes(kw));
    return hasSuspiciousTld && hasBrandKeyword;
  } catch {
    return false;
  }
}

export function scanPageLinks(doc = document) {
  const flagged = [];
  for (const anchor of doc.querySelectorAll("a[href]")) {
    if (isSuspiciousHref(anchor.href)) {
      anchor.style.outline = "2px solid #ef4444";
      anchor.title = "kshemOS Warning: Possible lookalike phishing link";
      flagged.push(anchor.href);
    }
  }
  return flagged;
}
