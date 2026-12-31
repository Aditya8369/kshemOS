from datetime import datetime, timezone
from html import escape
import re
from urllib.parse import urlparse
from uuid import uuid4

VPA_PATTERN = re.compile(r"\b([a-zA-Z0-9._\-]{2,256}@[a-zA-Z][a-zA-Z0-9.\-]{1,64})\b")
TELEGRAM_PATTERN = re.compile(
    r"(?:https?://)?(?:t\.me|telegram\.me)/([a-zA-Z0-9_]{4,64})|@([a-zA-Z0-9_]{5,32})\b",
    re.I,
)
URL_PATTERN = re.compile(
    r"(?:https?://)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+(?:/[^\s]*)?)",
    re.I,
)
APK_PATTERN = re.compile(r"\b[\w.\-]+\.apk\b", re.I)

FREEMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "yahoo.in",
    "outlook.com",
    "hotmail.com",
    "proton.me",
    "mail.com",
}

PERSONAL_UPI_HANDLES = {
    "ybl",
    "okicici",
    "okhdfcbank",
    "oksbi",
    "okaxis",
    "paytm",
    "ibl",
    "axl",
    "fbl",
    "upi",
    "apl",
    "icici",
}

BETTING_LURE_KEYWORDS = [
    "color prediction",
    "colour prediction",
    "wingo",
    "aviator",
    "1win",
    "big mumbai",
    "tc lottery",
    "91 club",
    "tiranga game",
    "damangame",
    "guaranteed winning",
    "agent salary",
    "recharge bonus",
    "first deposit bonus",
    "vip prediction",
    "telegram prediction",
    "sure shot period",
    "triple your money",
    "withdraw tax",
    "turnover requirement",
    "minimum withdrawal",
    "referral commission",
]

DISPOSABLE_TLDS = (
    ".xyz",
    ".top",
    ".vip",
    ".club",
    ".shop",
    ".site",
    ".online",
    ".click",
    ".icu",
    ".live",
    ".win",
    ".bet",
    ".apk",
)


def _extract_vpas(raw_text: str, explicit_vpas: list[str] | None = None) -> list[str]:
    vpas: set[str] = set()
    for item in explicit_vpas or []:
        cleaned = (item or "").strip().lower()
        if "@" in cleaned and "." not in cleaned.split("@", 1)[1]:
            vpas.add(cleaned)
    for match in VPA_PATTERN.findall(raw_text or ""):
        user, handle = match.split("@", 1)
        lower_handle = handle.lower()
        if lower_handle in FREEMAIL_DOMAINS or "." in lower_handle:
            continue
        if user and lower_handle:
            vpas.add(f"{user.lower()}@{lower_handle}")
    return sorted(vpas)


def _extract_telegram_channels(raw_text: str, explicit_channels: list[str] | None = None) -> list[str]:
    channels: set[str] = set()
    for ch in explicit_channels or []:
        cleaned = (ch or "").strip().lstrip("@")
        if cleaned:
            channels.add(f"https://t.me/{cleaned}" if not cleaned.startswith("http") else cleaned)
    for m_link, m_at in TELEGRAM_PATTERN.findall(raw_text or ""):
        handle = (m_link or m_at or "").strip()
        if not handle:
            continue
        lower_h = handle.lower()
        if lower_h in PERSONAL_UPI_HANDLES or lower_h in FREEMAIL_DOMAINS:
            continue
        if any(lower_h.endswith(tld) for tld in (".com", ".in", ".xyz", ".apk")):
            continue
        channels.add(f"https://t.me/{handle}")
    return sorted(channels)


def _inspect_apk_urls(raw_text: str, explicit_urls: list[str] | None = None) -> list[dict]:
    candidates: list[str] = []
    for u in explicit_urls or []:
        cleaned = (u or "").strip()
        if cleaned and cleaned not in candidates:
            candidates.append(cleaned)
    for match in URL_PATTERN.findall(raw_text or ""):
        if match not in candidates and "t.me/" not in match.lower():
            candidates.append(match)

    results = []
    for raw in candidates[:12]:
        parsed = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (parsed.hostname or "").lower().rstrip(".")
        if not host:
            continue
        is_apk = raw.lower().endswith(".apk") or ".apk?" in raw.lower() or "download" in raw.lower()
        disposable = any(host.endswith(tld) for tld in DISPOSABLE_TLDS)
        is_http = parsed.scheme.lower() == "http"
        results.append(
            {
                "url": raw,
                "hostname": host,
                "is_apk_sideload": is_apk,
                "has_disposable_tld": disposable,
                "is_insecure_http": is_http,
            }
        )
    return results


def _build_blocklist_exports(analysis: dict) -> dict:
    vpas = analysis["rotating_vpas"]
    channels = analysis["telegram_channels"]
    urls = [u["url"] for u in analysis["apk_urls"]]
    hosts = sorted({u["hostname"] for u in analysis["apk_urls"]})

    npci_csv_lines = ["vpa,risk_band,app_name,report_ref,reason"]
    for vpa in vpas:
        npci_csv_lines.append(
            f"{vpa},{analysis['risk_band'].upper()},{analysis['app_name']},{analysis['report_id']},Illegal offshore betting rotating mule VPA"
        )

    ncrp_summary_lines = [
        f"1930 / NPCI BLOCKLIST SUBMISSION — REF: {analysis['report_id']}",
        f"GENERATED (UTC): {analysis['analyzed_at']}",
        f"APP / FUNNEL NAME: {analysis['app_name']}",
        f"RISK SCORE: {analysis['risk_score']}/100 ({analysis['risk_band'].upper()})",
        f"ROTATION VELOCITY: ~Every {analysis['rotation_interval_hours']} hour(s)",
        "",
        f"1. ROTATING DEPOSIT VPAs ({len(vpas)}):",
        *([f"   - {v}" for v in vpas] or ["   - None extracted"]),
        "",
        f"2. TELEGRAM AGENT / PREDICTION CHANNELS ({len(channels)}):",
        *([f"   - {c}" for c in channels] or ["   - None extracted"]),
        "",
        f"3. APK SIDELOAD URLs / DOMAINS ({len(urls)}):",
        *([f"   - {u}" for u in urls] or ["   - None extracted"]),
        "",
        "RECOMMENDED ACTIONS:",
        "- Request NPCI/PSP mule-VPA review and freeze linked bank accounts via 1930 / cybercrime.gov.in.",
        "- Submit offshore betting domains & APK links to Sanchar Saathi / MeitY blocking desk.",
        "- Advise citizens never to sideload .apk betting apps or join Telegram 'sure-shot prediction' groups.",
    ]

    return {
        "npci_vpa_csv": "\n".join(npci_csv_lines),
        "domains_txt": "\n".join(hosts),
        "ncrp_1930_summary": "\n".join(ncrp_summary_lines),
    }


def analyze_betting_funnel(
    app_name: str = "",
    raw_funnel_text: str = "",
    deposit_vpas: list[str] | None = None,
    telegram_channels: list[str] | None = None,
    apk_urls: list[str] | None = None,
    rotation_interval_hours: float = 4.0,
) -> dict:
    clean_app = (app_name or "").strip() or "Unnamed Offshore Betting App"
    clean_text = (raw_funnel_text or "").strip()

    if not clean_text and not (deposit_vpas or []) and not (apk_urls or []) and not (telegram_channels or []):
        raise ValueError(
            "Provide betting funnel text, rotating deposit VPAs, Telegram channels, or APK download URLs."
        )

    vpas = _extract_vpas(clean_text, deposit_vpas)
    channels = _extract_telegram_channels(clean_text, telegram_channels)
    url_reports = _inspect_apk_urls(clean_text, apk_urls)
    apk_filenames = sorted(set(APK_PATTERN.findall(clean_text)))

    personal_vpas = [
        v for v in vpas if v.split("@", 1)[1].lower() in PERSONAL_UPI_HANDLES
    ]

    risk_score = 0
    flags = []

    if len(vpas) >= 2:
        risk_score += min(36, 18 + len(vpas) * 6)
        flags.append(
            {
                "code": "ROTATING_DEPOSIT_VPAS",
                "severity": "critical",
                "title": f"{len(vpas)} Rotating Deposit Mule VPA(s) Detected",
                "detail": f"Rapidly rotating VPAs ({', '.join(vpas[:5])}) are commonly used to bypass UPI velocity limits and bank freezes.",
            }
        )
    elif len(vpas) == 1:
        risk_score += 18
        flags.append(
            {
                "code": "SINGLE_UNVERIFIED_DEPOSIT_VPA",
                "severity": "medium",
                "title": f"Unverified Deposit VPA ({vpas[0]})",
                "detail": "Check whether the recipient is a personal mule account rather than a regulated merchant.",
            }
        )

    if personal_vpas:
        risk_score += 20
        flags.append(
            {
                "code": "PERSONAL_UPI_MULE_HANDLES",
                "severity": "high",
                "title": f"Personal Consumer UPI Handles Collecting Bets ({len(personal_vpas)})",
                "detail": "High likelihood of rented or compromised mule accounts routing funds offshore.",
            }
        )

    if rotation_interval_hours <= 6.0 and len(vpas) >= 2:
        risk_score += 18
        flags.append(
            {
                "code": "RAPID_VPA_ROTATION_CYCLE",
                "severity": "critical",
                "title": f"Fast VPA Rotation Cycle (~{rotation_interval_hours:g} hrs)",
                "detail": "Changing collection VPAs every few hours is a signature of organized offshore betting payment aggregators.",
            }
        )

    if channels:
        risk_score += min(24, 12 + len(channels) * 4)
        flags.append(
            {
                "code": "TELEGRAM_AGENT_FUNNEL",
                "severity": "high",
                "title": f"{len(channels)} Telegram Agent / Prediction Channel(s)",
                "detail": "Telegram groups coordinate fake 'prediction' signals and distribute fresh mule UPI handles.",
            }
        )

    apk_hits = [u for u in url_reports if u["is_apk_sideload"] or u["has_disposable_tld"]]
    if apk_hits or apk_filenames:
        risk_score += 28
        flags.append(
            {
                "code": "OFFSTORE_APK_SIDELOADING",
                "severity": "critical",
                "title": f"Off-Store APK Sideloading / Disposable Domain ({len(apk_hits) + len(apk_filenames)} hit(s))",
                "detail": "Betting APKs distributed outside official app stores bypass security checks and may embed malware/SMS interceptors.",
            }
        )

    lure_hits = sorted({kw for kw in BETTING_LURE_KEYWORDS if kw in clean_text.lower()})
    if lure_hits:
        risk_score += min(28, 12 + len(lure_hits) * 4)
        flags.append(
            {
                "code": "BETTING_PREDICTION_LURES",
                "severity": "high",
                "title": "Illegal Betting / Color-Prediction Lure Terms",
                "detail": f"Matched terms: {', '.join(lure_hits)}.",
            }
        )

    clamped_score = min(100, risk_score)
    risk_band = (
        "critical" if clamped_score >= 65 else "high" if clamped_score >= 35 else "medium" if clamped_score >= 20 else "low"
    )
    now = datetime.now(timezone.utc)
    report_id = f"BET-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    analysis = {
        "report_id": report_id,
        "analyzed_at": now.isoformat(),
        "app_name": clean_app,
        "rotation_interval_hours": max(0.25, float(rotation_interval_hours)),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": (
            "likely_illegal_betting_funnel"
            if clamped_score >= 65
            else "suspicious_payment_funnel"
            if clamped_score >= 35
            else "low_funnel_signal"
        ),
        "rotating_vpas": vpas,
        "personal_vpas": personal_vpas,
        "telegram_channels": channels,
        "apk_urls": url_reports,
        "apk_filenames": apk_filenames,
        "flags": flags,
    }
    analysis["exports"] = _build_blocklist_exports(analysis)
    return analysis