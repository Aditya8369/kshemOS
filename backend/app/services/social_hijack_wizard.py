from datetime import datetime, timezone
from html import escape
from uuid import uuid4

PLATFORM_RECOVERY_PLAYBOOKS = {
    "whatsapp": {
        "display_name": "WhatsApp",
        "official_recovery_url": "https://faq.whatsapp.com",
        "support_email": "support@whatsapp.com",
        "lockout_timeline_hours": 12,
        "steps": [
            "Open WhatsApp, enter your registered mobile number, and request a fresh 6-digit SMS registration code immediately to kick out the hijacker.",
            "If prompted for a Two-Step Verification PIN you did not set, wait out the cooldown timer (typically up to 7 days if you cannot reset via email) while notifying contacts via SMS/calls.",
            "Email support@whatsapp.com with the subject 'Lost/Stolen: Please deactivate my account' and your full number in international format (+91...).",
            "Once regained, go to Settings -> Linked Devices and log out all unrecognized web/desktop sessions.",
            "Enable Settings -> Account -> Two-step verification with a strong 6-digit PIN and a recovery email.",
        ],
    },
    "instagram": {
        "display_name": "Instagram",
        "official_recovery_url": "https://www.instagram.com/hacked/",
        "support_email": "Meta In-App Hacked Flow",
        "lockout_timeline_hours": 24,
        "steps": [
            "Visit https://www.instagram.com/hacked/ from a trusted phone or browser and select 'My account was hacked'.",
            "Check your email inbox for a security alert from security@mail.instagram.com and click 'Secure my account' / 'Revert this change' if your email was swapped.",
            "Request a login link or video-selfie identity verification inside the Instagram app if the attacker changed your password and 2FA.",
            "After recovery, go to Accounts Center -> Password and security -> Where you're logged in, and remove all unknown devices.",
            "Turn on Two-Factor Authentication using an authenticator app (not SMS) and save your backup recovery codes offline.",
        ],
    },
    "facebook": {
        "display_name": "Facebook",
        "official_recovery_url": "https://www.facebook.com/hacked",
        "support_email": "Meta In-App Hacked Flow",
        "lockout_timeline_hours": 24,
        "steps": [
            "Navigate directly to https://www.facebook.com/hacked and click 'My account is compromised'.",
            "Enter the email address or phone number previously linked to the account and follow Meta's identity confirmation steps.",
            "Check your email for messages from security@facebookmail.com to revert unauthorized email or phone-number changes.",
            "Once inside, open Accounts Center -> Password and security -> Where you're logged in, and terminate unfamiliar sessions.",
            "Enable authenticator-app 2FA and review authorized third-party apps/connected Instagram accounts.",
        ],
    },
}

DEFAULT_PRECAUTIONS = [
    "Do NOT pay any 'recovery fee' or hire third-party hackers/agents on Instagram or Telegram promising to unlock your account.",
    "Never share 6-digit SMS OTPs, WhatsApp verification codes, or call-forwarding codes (*21*, **67*, *401*).",
    "Ask at least 2–3 friends who received the emergency UPI request to screenshot the chat, the scammer's UPI VPA, and any payment UTRs.",
]


def _normalize_platform(platform: str) -> str:
    key = (platform or "whatsapp").strip().lower()
    if key in PLATFORM_RECOVERY_PLAYBOOKS:
        return key
    if "insta" in key:
        return "instagram"
    if "fb" in key or "face" in key:
        return "facebook"
    return "whatsapp"


def _build_friend_warning_broadcasts(
    victim_name: str,
    platform_display: str,
    hijacked_handle: str,
    scammer_vpa: str,
    demanded_amount_inr: float,
) -> dict:
    amount_str = f"INR {demanded_amount_inr:,.0f}" if demanded_amount_inr > 0 else "emergency money"
    vpa_clause = f" to UPI ID '{scammer_vpa}'" if scammer_vpa else ""

    short_sms = (
        f"URGENT: My {platform_display} ({hijacked_handle}) is HACKED. "
        f"Please IGNORE any message asking for {amount_str}{vpa_clause}. "
        f"It is a scammer, NOT me ({victim_name}). Do not send money or OTPs. Please report the account."
    )

    whatsapp_status_broadcast = (
        f"🚨 *ACCOUNT HACKED WARNING — {victim_name.upper()}* 🚨\n\n"
        f"My *{platform_display}* account (`{hijacked_handle}`) has been compromised.\n"
        f"If you receive any message asking for *{amount_str}* via UPI{vpa_clause} "
        f"or claiming a medical/travel emergency, *DO NOT PAY*.\n\n"
        f"✅ Call me directly on my regular number to verify.\n"
        f"✅ Please screenshot the scam message + UPI ID and report the account."
    )

    email_alert = (
        f"Subject: Urgent Security Alert — My {platform_display} Account Was Compromised\n\n"
        f"Hi everyone,\n\n"
        f"I am writing to let you know that my {platform_display} account ({hijacked_handle}) "
        f"was hijacked. The attacker may message contacts requesting {amount_str}{vpa_clause} "
        f"under a false emergency.\n\n"
        f"Please do not transfer funds, scan QR codes, or share any OTPs. If you received a message "
        f"or already sent money, please save screenshots/UTRs and call 1930 (cybercrime.gov.in) right away.\n\n"
        f"Regards,\n{victim_name}"
    )

    return {
        "short_sms": short_sms,
        "whatsapp_status_broadcast": whatsapp_status_broadcast,
        "email_alert": email_alert,
    }


def _build_1930_evidence_log(plan: dict) -> dict:
    lines = [
        f"NCRP (1930) SOCIAL ACCOUNT HIJACK & IMPERSONATION LOG — REF: {plan['case_id']}",
        f"GENERATED (UTC): {plan['generated_at']}",
        f"PLATFORM: {plan['platform_display']}",
        f"VICTIM NAME: {plan['victim_name']}",
        f"HIJACKED HANDLE / NUMBER: {plan['hijacked_handle']}",
        f"SCAMMER DEMANDED UPI VPA: {plan['scammer_vpa'] or 'Not captured yet'}",
        f"APPROX. AMOUNT REQUESTED: INR {plan['demanded_amount_inr']:,.2f}",
        f"CONTACTS AFFECTED / LOSSES REPORTED: {'YES — Financial loss reported (Golden Hour 1930 Urgent)' if plan['contacts_lost_money'] else 'Prevention / Attempted Fraud'}",
        f"DISCOVERED AT (LOCAL/UTC): {plan['discovered_at'] or 'Recent'}",
        "",
        "1. INCIDENT NOTES",
        f"   {plan['incident_notes'] or 'Account compromised; attacker impersonating account holder to solicit emergency UPI transfers.'}",
        "",
        "2. RECOMMENDED EVIDENCE TO ATTACH AT cybercrime.gov.in",
        "   - Screenshot of hijacked profile / handle URL and 'Account Changed' email alert.",
        "   - Screenshots from friends showing emergency UPI request messages and scammer VPA/QR.",
        "   - Bank UTR / transaction reference numbers for any friend who transferred money.",
        "   - Call log / SMS showing suspicious OTP or link prior to account takeover.",
        "",
        "3. OFFICIAL RECOVERY & REPORTING CHANNELS",
        f"   - Platform Recovery: {plan['playbook']['official_recovery_url']}",
        "   - National Cyber Crime Helpline: 1930 (Call immediately if money was sent)",
        "   - NCRP Portal: https://cybercrime.gov.in",
        "   - Sanchar Saathi (Chakshu): https://sancharsaathi.gov.in",
    ]
    plain_text = "\n".join(lines)

    steps_html = "".join(f"<li>{escape(s)}</li>" for s in plan["playbook"]["steps"])
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>Social Hijack Recovery & 1930 Log — {escape(plan['case_id'])}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 900px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #fee2e2; color: #991b1b; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  pre {{ white-space: pre-wrap; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; font-size: 12px; }}
  h2 {{ font-size: 16px; margin-top: 20px; border-bottom: 1px solid #cbd5e1; padding-bottom: 4px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">SOCIAL HIJACK & IMPERSONATION RECOVERY PACKET</span>
    <h1>{escape(plan['platform_display'])} Recovery & 1930 Evidence Log</h1>
    <div><strong>Case Ref:</strong> <code>{escape(plan['case_id'])}</code> • <strong>Victim:</strong> {escape(plan['victim_name'])}</div>
  </div>
  <h2>1. Platform Recovery Steps</h2>
  <ol>{steps_html}</ol>
  <h2>2. Friend-Warning Broadcast (WhatsApp / SMS)</h2>
  <pre>{escape(plan['broadcasts']['whatsapp_status_broadcast'])}</pre>
  <h2>3. 1930 / NCRP Impersonation Evidence Log</h2>
  <pre>{escape(plain_text)}</pre>
</body>
</html>"""

    return {"plain_text": plain_text, "html": html}


def build_social_hijack_plan(
    platform: str = "whatsapp",
    victim_name: str = "",
    hijacked_handle: str = "",
    scammer_vpa: str = "",
    demanded_amount_inr: float = 0.0,
    contacts_lost_money: bool = False,
    discovered_at: str = "",
    incident_notes: str = "",
) -> dict:
    clean_name = (victim_name or "").strip() or "Account Owner"
    clean_handle = (hijacked_handle or "").strip()
    if not clean_handle:
        raise ValueError("Provide the hijacked phone number, username, or profile handle.")

    platform_key = _normalize_platform(platform)
    playbook = PLATFORM_RECOVERY_PLAYBOOKS[platform_key]
    now = datetime.now(timezone.utc)
    case_id = f"HIJ-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    broadcasts = _build_friend_warning_broadcasts(
        victim_name=clean_name,
        platform_display=playbook["display_name"],
        hijacked_handle=clean_handle,
        scammer_vpa=(scammer_vpa or "").strip(),
        demanded_amount_inr=max(0.0, float(demanded_amount_inr or 0)),
    )

    plan = {
        "case_id": case_id,
        "generated_at": now.isoformat(),
        "platform": platform_key,
        "platform_display": playbook["display_name"],
        "victim_name": clean_name,
        "hijacked_handle": clean_handle,
        "scammer_vpa": (scammer_vpa or "").strip() or None,
        "demanded_amount_inr": round(max(0.0, float(demanded_amount_inr or 0)), 2),
        "contacts_lost_money": bool(contacts_lost_money),
        "discovered_at": (discovered_at or "").strip() or None,
        "incident_notes": (incident_notes or "").strip(),
        "playbook": playbook,
        "precautions": DEFAULT_PRECAUTIONS,
        "broadcasts": broadcasts,
    }
    plan["evidence_log"] = _build_1930_evidence_log(plan)
    return plan