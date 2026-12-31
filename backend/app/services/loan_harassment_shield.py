from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

APK_PACKAGE_PATTERN = re.compile(
    r"\b([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){2,})\b",
    re.I,
)
PLAY_ID_PATTERN = re.compile(r"[?&]id=([a-zA-Z0-9._]+)")

KNOWN_NBFC_REGISTRY = {
    "bajaj finance": {"legal_name": "Bajaj Finance Limited", "cor": "N-13.02096", "category": "NBFC-ICC"},
    "krazybee": {"legal_name": "Krazybee Services Pvt Ltd (KreditBee)", "cor": "N-02.00281", "category": "NBFC"},
    "navi finserv": {"legal_name": "Navi Finserv Limited", "cor": "N-02.00321", "category": "NBFC"},
    "bhanix": {"legal_name": "Bhanix Finance and Investment Ltd (CASHe)", "cor": "N-13.02180", "category": "NBFC"},
    "tata capital": {"legal_name": "Tata Capital Limited", "cor": "N-13.01900", "category": "NBFC"},
    "mahindra finance": {"legal_name": "Mahindra & Mahindra Financial Services Ltd", "cor": "N-13.00996", "category": "NBFC"},
    "northern arc": {"legal_name": "Northern Arc Capital Limited", "cor": "N-07.00430", "category": "NBFC"},
    "vivriti": {"legal_name": "Vivriti Capital Limited", "cor": "N-07.00836", "category": "NBFC"},
    "hdfc bank": {"legal_name": "HDFC Bank Limited", "cor": "SCB-HDFC", "category": "Scheduled Commercial Bank"},
    "icici bank": {"legal_name": "ICICI Bank Limited", "cor": "SCB-ICIC", "category": "Scheduled Commercial Bank"},
}

EXTORTION_KEYWORD_RULES = [
    {
        "code": "MORPHED_PHOTO_BLACKMAIL",
        "severity": "critical",
        "weight": 42,
        "title": "Morphed / Obscene Photo Blackmail Threat",
        "statutes": [
            "IT Act Sec 66E (Privacy Violation)",
            "IT Act Sec 67 / 67A (Publishing Obscene Material)",
            "BNS Sec 308 (Extortion)",
        ],
        "keywords": [
            "morph",
            "nude",
            "edited photo",
            "obscene",
            "viral",
            "deepfake",
            "expose photo",
            "gallery",
            "adult photo",
            "fake profile",
        ],
    },
    {
        "code": "CONTACT_LIST_EXTORTION",
        "severity": "critical",
        "weight": 34,
        "title": "Contact-List Scraping & Public Shaming",
        "statutes": [
            "IT Act Sec 43A / 66 (Unauthorized Data Access)",
            "BNS Sec 356 (Defamation)",
            "RBI Digital Lending Directions (2022)",
        ],
        "keywords": [
            "contact list",
            "all contacts",
            "whatsapp group",
            "parents",
            "family",
            "boss",
            "colleagues",
            "relative",
            "defame",
            "shame",
        ],
    },
    {
        "code": "PREDATORY_7DAY_TERMS",
        "severity": "high",
        "weight": 22,
        "title": "Predatory 7-Day Tenure / Hidden Deduction",
        "statutes": [
            "RBI Key Fact Statement (KFS) Mandate",
            "BNS Sec 318 (Cheating)",
        ],
        "keywords": [
            "7 day",
            "7-day",
            "6 day",
            "deducted 40%",
            "processing fee",
            "hourly penalty",
            "double penalty",
            "repay today",
        ],
    },
    {
        "code": "PERSONAL_UPI_REPAYMENT",
        "severity": "high",
        "weight": 20,
        "title": "Coercive Personal UPI / Off-Escrow Demand",
        "statutes": ["RBI Digital Lending Directions (Direct RE Repayment)"],
        "keywords": [
            "personal upi",
            "send screenshot",
            "paytm",
            "phonepe personal",
            "no receipt",
            "third party account",
        ],
    },
    {
        "code": "PHYSICAL_OR_FAKE_LEGAL_THREAT",
        "severity": "high",
        "weight": 24,
        "title": "Criminal Intimidation / Fake Warrant Threat",
        "statutes": ["BNS Sec 351 (Criminal Intimidation)", "BNS Sec 204 (Personating Public Servant)"],
        "keywords": [
            "police warrant",
            "arrest",
            "come to house",
            "goons",
            "fake fir",
            "kill",
            "destroy",
            "court notice",
        ],
    },
]

PERMISSION_REVOCATION_GUIDE = [
    "Android: Settings -> Apps -> [Loan App] -> Permissions -> Deny Contacts, Camera, Photos/Media, SMS, Phone, and Location.",
    "Android: Settings -> Apps -> Special app access -> Display over other apps -> Turn OFF for the loan app.",
    "Do NOT uninstall the app until you have saved screenshots of the app info page, APK package name, loan ID, and harassment messages.",
    "Disable WhatsApp auto-download and restrict 'Who can add me to groups' to 'My Contacts' (Settings -> Privacy -> Groups).",
    "Notify close family/colleagues proactively with a short note that your contacts may be targeted by an unlicensed app scam.",
]


def _extract_apk_packages(text: str, play_store_url: str = "", explicit_pkg: str = "") -> list[str]:
    found: set[str] = set()
    if explicit_pkg.strip():
        found.add(explicit_pkg.strip())
    for match in PLAY_ID_PATTERN.findall(f"{play_store_url} {text}"):
        found.add(match)
    for match in APK_PACKAGE_PATTERN.findall(text):
        lower = match.lower()
        # Filter out common web domains mistakenly matching dotted syntax
        if lower.endswith((".com", ".in", ".org", ".net", ".gov.in", ".co.in", ".xyz", ".shop")):
            continue
        if lower.startswith(("com.", "in.", "org.", "io.", "app.", "net.")):
            found.add(match)
    return sorted(found)


def _check_nbfc_claim(claimed_nbfc: str) -> dict:
    clean = (claimed_nbfc or "").strip()
    if not clean:
        return {
            "claimed": None,
            "status": "missing_nbfc_disclosure",
            "matched_entity": None,
            "note": "No regulated NBFC or bank disclosed. RBI mandates every digital lending app to prominently display its partner RE.",
        }

    lower = clean.lower()
    for key, meta in KNOWN_NBFC_REGISTRY.items():
        if key in lower:
            return {
                "claimed": clean,
                "status": "matched_known_re_pattern",
                "matched_entity": meta,
                "note": f"Name resembles '{meta['legal_name']}' ({meta['cor']}). Verify on the official RE website that this app is an authorized LSP.",
            }

    return {
        "claimed": clean,
        "status": "unverified_nbfc_mismatch",
        "matched_entity": None,
        "note": f"'{clean}' did not match known RBI-regulated NBFC/bank patterns in the local registry. Cross-check https://rbi.org.in before paying.",
    }


def _build_takedown_packets(triage: dict) -> dict:
    pkg_str = ", ".join(triage["extracted_apk_packages"]) or "Not provided (attach APK / App Info screenshot)"
    statutes_str = ", ".join(triage["applicable_statutes"]) or "IT Act Sec 43A/66E/67 & BNS Sec 308/351/356"

    rbi_sachet_draft = "\n".join(
        [
            f"RBI SACHET COMPLAINT DRAFT — REF: {triage['packet_id']}",
            f"DATE (UTC): {triage['triaged_at']}",
            f"APP NAME: {triage['app_name']}",
            f"APK PACKAGE(S): {pkg_str}",
            f"CLAIMED NBFC / RE: {triage['nbfc_check']['claimed'] or 'Not disclosed'} ({triage['nbfc_check']['status']})",
            f"HARASSMENT / RECOVERY HANDLE: {triage['harassment_contact']}",
            f"DEMANDED AMOUNT: INR {triage['demanded_amount_inr']:,.2f}",
            f"RISK SCORE: {triage['risk_score']}/100 ({triage['risk_band'].upper()})",
            "",
            "SUMMARY OF VIOLATION:",
            triage["evidence_text"],
            "",
            "PORTAL: https://sachet.rbi.org.in (File under Unregistered / Illegal Digital Lending App)",
        ]
    )

    play_store_abuse_draft = "\n".join(
        [
            f"GOOGLE PLAY POLICY ABUSE & TAKEDOWN REPORT — REF: {triage['packet_id']}",
            f"APP NAME: {triage['app_name']}",
            f"PACKAGE ID(S): {pkg_str}",
            f"STORE URL: {triage['play_store_url'] or 'Sideloaded APK / Off-Store Distribution'}",
            "VIOLATED POLICIES: Personal Loans Policy (Predatory 7-day/short tenure), User Data & Contacts Scraping, Harassment/Extortion.",
            "",
            "EVIDENCE EXCERPT:",
            triage["evidence_text"][:1000],
            "",
            "SUBMIT AT: https://support.google.com/googleplay/android-developer/contact/takedown",
        ]
    )

    cyber_cell_draft = "\n".join(
        [
            f"NCRP (1930) / CYBER-CELL COMPLAINT DRAFT — REF: {triage['packet_id']}",
            f"INCIDENT CATEGORY: Online Financial Fraud / Instant Loan App Extortion",
            f"APP NAME: {triage['app_name']} | PACKAGE(S): {pkg_str}",
            f"APPLICABLE PROVISIONS: {statutes_str}",
            f"SUSPECT CONTACT / UPI: {triage['harassment_contact']}",
            f"AMOUNT DEMANDED: INR {triage['demanded_amount_inr']:,.2f}",
            "",
            "STATEMENT:",
            triage["evidence_text"],
            "",
            "ACTION: Report immediately at https://cybercrime.gov.in or dial 1930.",
        ]
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Loan Harassment Takedown Packet — {escape(triage['packet_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 960px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  pre {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; white-space: pre-wrap; font-size: 12px; }}
  h2 {{ font-size: 16px; margin-top: 20px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">RBI SACHET + GOOGLE PLAY + 1930 TAKEDOWN PACKET</span>
    <h1>Predatory Loan App Triage & Extortion Escalation Dossier</h1>
    <div><strong>Packet ID:</strong> <code>{escape(triage['packet_id'])}</code> • <strong>Risk Score:</strong> {triage['risk_score']}/100 ({escape(triage['risk_band'].upper())})</div>
  </div>
  <h2>1. RBI Sachet Draft</h2>
  <pre>{escape(rbi_sachet_draft)}</pre>
  <h2>2. Google Play Abuse Takedown Draft</h2>
  <pre>{escape(play_store_abuse_draft)}</pre>
  <h2>3. Cyber-Cell / NCRP 1930 Complaint Draft</h2>
  <pre>{escape(cyber_cell_draft)}</pre>
</body>
</html>"""

    return {
        "rbi_sachet_draft": rbi_sachet_draft,
        "play_store_abuse_draft": play_store_abuse_draft,
        "cyber_cell_draft": cyber_cell_draft,
        "html": html,
    }


def triage_loan_app_harassment(
    app_name: str = "",
    apk_package: str = "",
    play_store_url: str = "",
    claimed_nbfc: str = "",
    harassment_contact: str = "",
    demanded_amount_inr: float = 0.0,
    evidence_text: str = "",
) -> dict:
    clean_app = (app_name or "").strip()
    clean_text = (evidence_text or "").strip()
    if not clean_app and not clean_text and not apk_package.strip():
        raise ValueError("Provide a loan app name, APK package name, or harassment message text.")

    packages = _extract_apk_packages(clean_text, play_store_url, apk_package)
    nbfc_check = _check_nbfc_claim(claimed_nbfc)
    lower_text = clean_text.lower()

    risk_score = 0
    if nbfc_check["status"] == "missing_nbfc_disclosure":
        risk_score += 24
    elif nbfc_check["status"] == "unverified_nbfc_mismatch":
        risk_score += 22

    findings = []
    statutes: set[str] = set()
    for rule in EXTORTION_KEYWORD_RULES:
        hits = sorted({kw for kw in rule["keywords"] if kw in lower_text})
        if hits:
            risk_score += rule["weight"]
            statutes.update(rule["statutes"])
            findings.append(
                {
                    "code": rule["code"],
                    "severity": rule["severity"],
                    "title": rule["title"],
                    "statutes": rule["statutes"],
                    "matched_keywords": hits,
                }
            )

    if not play_store_url.strip() and packages:
        risk_score += 14
        findings.append(
            {
                "code": "SIDELOADED_APK_DISTRIBUTION",
                "severity": "high",
                "title": "Off-Store / Sideloaded APK Package Detected",
                "statutes": ["IT Act Sec 66 / RBI Digital Lending Directions"],
                "matched_keywords": packages,
            }
        )

    clamped_score = min(100, risk_score)
    risk_band = (
        "critical" if clamped_score >= 65 else "high" if clamped_score >= 35 else "medium" if clamped_score >= 20 else "low"
    )
    now = datetime.now(timezone.utc)
    packet_id = f"SHIELD-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    triage = {
        "packet_id": packet_id,
        "triaged_at": now.isoformat(),
        "app_name": clean_app or "Unnamed Loan App",
        "play_store_url": (play_store_url or "").strip() or None,
        "extracted_apk_packages": packages,
        "nbfc_check": nbfc_check,
        "harassment_contact": (harassment_contact or "Unknown Caller / UPI").strip(),
        "demanded_amount_inr": round(max(0.0, float(demanded_amount_inr)), 2),
        "evidence_text": clean_text,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "applicable_statutes": sorted(statutes),
        "findings": findings,
        "permission_revocation_guide": PERMISSION_REVOCATION_GUIDE,
    }

    triage["packets"] = _build_takedown_packets(triage)
    return triage