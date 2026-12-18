"""Rule-based Cybercrime Victim Recovery Recommendation Engine & Metrics Calculator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

INCIDENT_CATEGORIES: dict[str, dict[str, str]] = {
    "upi_payment_fraud": {
        "id": "upi_payment_fraud",
        "label": "UPI / Payment Fraud",
        "description": "Unauthorized UPI collect/pay requests, QR scams, or fake merchant payments.",
    },
    "online_banking_fraud": {
        "id": "online_banking_fraud",
        "label": "Online Banking Fraud",
        "description": "Unauthorized netbanking, IMPS/NEFT/RTGS, or debit/credit card transactions.",
    },
    "phishing_fake_website": {
        "id": "phishing_fake_website",
        "label": "Phishing or Fake Websites",
        "description": "Deceptive links, lookalike banking/government portals, or fake KYC pages.",
    },
    "social_media_compromise": {
        "id": "social_media_compromise",
        "label": "Social Media Account Compromise",
        "description": "Hacked WhatsApp, Instagram, Facebook, Telegram, or email accounts.",
    },
    "identity_theft": {
        "id": "identity_theft",
        "label": "Identity Theft (Aadhaar / PAN / KYC)",
        "description": "Misuse of Aadhaar, PAN, SIM swap, or unauthorized loan/account openings.",
    },
    "otp_credential_theft": {
        "id": "otp_credential_theft",
        "label": "OTP or Credential Theft",
        "description": "Tricked into sharing an OTP, banking password, or verification code.",
    },
    "remote_access_scam": {
        "id": "remote_access_scam",
        "label": "Remote Access / Screen-Sharing Scam",
        "description": "Installed AnyDesk, TeamViewer, QuickSupport, or unknown APK apps.",
    },
    "investment_job_scam": {
        "id": "investment_job_scam",
        "label": "Investment or Job Scam",
        "description": "Fake trading apps, task scams, or fraudulent job/loan processing fees.",
    },
    "other_cybercrime": {
        "id": "other_cybercrime",
        "label": "Other Cybercrime",
        "description": "Digital arrest threats, sextortion, impersonation, or other online fraud.",
    },
}

ACTION_CATEGORIES: dict[str, str] = {
    "immediate_actions": "Immediate Actions",
    "financial_protection": "Financial Protection",
    "official_reporting": "Official Reporting",
    "account_security": "Account Security",
    "device_security": "Device Security",
    "follow_up_actions": "Follow-up Actions",
}

VALID_PRIORITIES = {"critical", "high", "medium", "low"}
VALID_ACTION_STATUSES = {"pending", "in_progress", "completed"}

RECOVERY_SAFETY_DISCLAIMER = (
    "KshemOS provides structured recovery guidance and connects you to official Indian reporting channels. "
    "It does not guarantee financial recovery, cannot automatically freeze accounts or reverse transactions, "
    "and will never ask for your OTPs, UPI PINs, passwords, or CVVs."
)

FINANCIAL_CATEGORIES = {"upi_payment_fraud", "online_banking_fraud", "investment_job_scam"}
COMPROMISE_CATEGORIES = {
    "social_media_compromise",
    "otp_credential_theft",
    "remote_access_scam",
    "phishing_fake_website",
}


@dataclass(frozen=True)
class ActionTemplate:
    action_key: str
    title: str
    description: str
    priority: str
    category: str
    steps: tuple[str, ...]
    official_resource_label: str | None = None
    official_resource_url: str | None = None
    kshemos_view_key: str | None = None
    kshemos_tool_label: str | None = None


def validate_incident_category(category: str) -> str:
    cleaned = (category or "").strip().lower()
    if cleaned not in INCIDENT_CATEGORIES:
        raise ValueError(f"Unsupported incident category '{category}'.")
    return cleaned


def generate_recovery_actions(
    *,
    incident_category: str,
    financial_loss_occurred: bool,
    account_or_device_compromised: bool,
    official_complaint_submitted: bool,
) -> list[dict[str, Any]]:
    """Generate a prioritized, personalized list of recovery actions."""
    cat = validate_incident_category(incident_category)
    is_financial = financial_loss_occurred or (cat in FINANCIAL_CATEGORIES)
    is_compromised = account_or_device_compromised or (cat in COMPROMISE_CATEGORIES)

    templates: list[ActionTemplate] = []

    # 1. Immediate Actions
    if is_financial:
        templates.append(
            ActionTemplate(
                action_key="call_1930_helpline",
                title="Call National Cybercrime Helpline 1930 Immediately",
                description=(
                    "Report financial cyber fraud to 1930 as early as possible so law enforcement "
                    "can initiate fund-hold alerts across the banking network."
                ),
                priority="critical",
                category="immediate_actions",
                steps=(
                    "Dial 1930 from your phone (available 24x7 across India).",
                    "Keep transaction date/time, amount, UTR/reference number, and beneficiary bank/UPI ID ready.",
                    "Note down the acknowledgement or complaint reference number provided.",
                ),
                official_resource_label="National Cybercrime Helpline (1930)",
                official_resource_url="tel:1930",
                kshemos_view_key="portal",
                kshemos_tool_label="Open Citizen Reporting & 1930 Packet",
            )
        )

    if is_compromised or cat == "remote_access_scam":
        templates.append(
            ActionTemplate(
                action_key="stop_remote_access_and_network",
                title="Disconnect Remote Access & Isolate Compromised Device",
                description=(
                    "Prevent attackers from observing OTPs or controlling your device by immediately "
                    "ending screen-sharing and disconnecting from the internet."
                ),
                priority="critical" if cat == "remote_access_scam" else "high",
                category="immediate_actions",
                steps=(
                    "Turn off Wi-Fi and mobile data temporarily if active unauthorized control is suspected.",
                    "Uninstall remote-control apps (AnyDesk, TeamViewer, QuickSupport, RustDesk) or unknown APK files.",
                    "Do not accept any incoming support calls or re-install any app requested by the caller.",
                ),
            )
        )

    # 2. Financial Protection
    if is_financial or cat in {"otp_credential_theft", "identity_theft"}:
        templates.append(
            ActionTemplate(
                action_key="freeze_cards_and_bank_channels",
                title="Block Compromised Cards, UPI & Netbanking via Official Bank Channels",
                description=(
                    "Contact your bank's official customer care or mobile app to freeze compromised "
                    "debit/credit cards, disable UPI/netbanking temporarily, and raise a dispute."
                ),
                priority="critical" if is_financial else "high",
                category="financial_protection",
                steps=(
                    "Use only the official phone number on the back of your bank card or the official bank app.",
                    "Request temporary blocking of affected cards, UPI IDs, or netbanking access.",
                    "Ask for a formal dispute/chargeback reference number and note the RBI zero-liability reporting window.",
                ),
                official_resource_label="RBI Sachet / Banking Guidance",
                official_resource_url="https://www.rbi.org.in/",
                kshemos_view_key="emergency-killswitch",
                kshemos_tool_label="Open Emergency Kill-Switch & Bank Freeze Codes",
            )
        )

    if cat == "identity_theft":
        templates.append(
            ActionTemplate(
                action_key="lock_aadhaar_biometrics",
                title="Lock Aadhaar Biometrics & Monitor Credit Bureau Reports",
                description=(
                    "Prevent unauthorized SIM issuance or e-KYC loans by locking your Aadhaar biometrics "
                    "and checking for unfamiliar credit inquiries."
                ),
                priority="high",
                category="financial_protection",
                steps=(
                    "Visit myAadhaar (UIDAI) to enable Biometric Lock.",
                    "Check Sanchar Saathi (TAFCOP) to verify mobile numbers registered in your name.",
                    "Review your CIBIL/Experian credit report for any unauthorized loan or card applications.",
                ),
                official_resource_label="UIDAI myAadhaar Portal",
                official_resource_url="https://myaadhaar.uidai.gov.in/",
                kshemos_view_key="emergency-killswitch",
                kshemos_tool_label="Open Aadhaar Lock & Kill-Switch",
            )
        )

    # 3. Official Reporting
    if not official_complaint_submitted:
        templates.append(
            ActionTemplate(
                action_key="file_ncrp_complaint",
                title="Submit Official Complaint on National Cyber Crime Reporting Portal",
                description=(
                    "File a formal complaint at cybercrime.gov.in with accurate incident details "
                    "and save your acknowledgement number in this tracker."
                ),
                priority="critical" if is_financial else "high",
                category="official_reporting",
                steps=(
                    "Visit https://cybercrime.gov.in/ and select 'Report Other Cyber Crime' or 'Financial Fraud'.",
                    "Upload transaction receipts, suspect phone/UPI/URL details, and screenshots.",
                    "Save the generated Acknowledgement Number and enter it in the Complaint Reference section here.",
                ),
                official_resource_label="National Cyber Crime Reporting Portal",
                official_resource_url="https://cybercrime.gov.in/",
                kshemos_view_key="portal",
                kshemos_tool_label="Open Citizen Reporting Portal",
            )
        )
    else:
        templates.append(
            ActionTemplate(
                action_key="record_and_track_ncrp_ack",
                title="Record Acknowledgement Number & Track Official Complaint Status",
                description=(
                    "Keep your cybercrime.gov.in or 1930 acknowledgement number saved and monitor "
                    "updates from your local cyber police station."
                ),
                priority="high",
                category="official_reporting",
                steps=(
                    "Enter your official acknowledgement/reference number in this recovery journey.",
                    "Check complaint status periodically on https://cybercrime.gov.in/.",
                    "Respond promptly if the investigating officer requests additional transaction or chat records.",
                ),
                official_resource_label="Track Status on cybercrime.gov.in",
                official_resource_url="https://cybercrime.gov.in/",
            )
        )

    templates.append(
        ActionTemplate(
            action_key="preserve_digital_evidence",
            title="Preserve Screenshots, Transaction Logs & Suspect Identifiers",
            description=(
                "Do not delete scam chats, SMS messages, call logs, or bank alerts. Securely hash "
                "and preserve them for police and bank verification."
            ),
            priority="high",
            category="official_reporting",
            steps=(
                "Take clear screenshots showing timestamps, sender numbers/handles, URLs, and UTR numbers.",
                "Export bank/UPI statements covering the incident date.",
                "Upload preserved evidence hashes to the KshemOS Evidence Portal.",
            ),
            kshemos_view_key="evidence-upload",
            kshemos_tool_label="Open Citizen Evidence Upload",
        )
    )

    if cat == "phishing_fake_website":
        templates.append(
            ActionTemplate(
                action_key="inspect_and_report_phishing_url",
                title="Inspect Suspect URL & Prepare Domain Abuse Takedown",
                description=(
                    "Analyze the suspicious link for lookalike patterns and generate an abuse "
                    "takedown notice for the hosting/registrar provider."
                ),
                priority="high",
                category="official_reporting",
                steps=(
                    "Run the suspicious URL through LinkShield without opening it directly.",
                    "Use the Domain Abuse Takedown tool to document registrar/hosting details for reporting.",
                ),
                kshemos_view_key="link-shield",
                kshemos_tool_label="Open LinkShield URL Checker",
            )
        )

    # 4. Account Security
    if is_compromised or cat in {"otp_credential_theft", "social_media_compromise", "phishing_fake_website"}:
        templates.append(
            ActionTemplate(
                action_key="rotate_passwords_and_revoke_sessions",
                title="Change Passwords & Revoke Active Sessions from a Clean Device",
                description=(
                    "Sign out all active sessions on email, banking, and social accounts, and set "
                    "unique passwords you have never used before."
                ),
                priority="high",
                category="account_security",
                steps=(
                    "Use a trusted, uncompromised device to change your primary email password first.",
                    "Use 'Log out of all devices / active sessions' in Google, Apple, WhatsApp, and social apps.",
                    "Set unique passwords for every banking and financial account.",
                ),
                kshemos_view_key="account-takeover-estimator",
                kshemos_tool_label="Open Account Takeover Estimator",
            )
        )
        templates.append(
            ActionTemplate(
                action_key="enable_strong_mfa",
                title="Enable App-Based Multi-Factor Authentication (MFA)",
                description=(
                    "Protect email, social media, and banking logins with authenticator-app MFA "
                    "and review SIM/linked-device settings."
                ),
                priority="medium",
                category="account_security",
                steps=(
                    "Enable 2-Step Verification on WhatsApp (PIN), email, and social accounts.",
                    "Prefer authenticator apps over SMS OTPs where supported.",
                    "Check WhatsApp 'Linked Devices' and remove any unrecognized browser or desktop sessions.",
                ),
                kshemos_view_key="mfa-readiness-checker",
                kshemos_tool_label="Open MFA Readiness Checker",
            )
        )

    # 5. Device Security
    if account_or_device_compromised or cat in {"remote_access_scam", "phishing_fake_website", "other_cybercrime"}:
        templates.append(
            ActionTemplate(
                action_key="audit_device_apps_and_permissions",
                title="Audit Installed Apps, Accessibility Permissions & Malware",
                description=(
                    "Remove suspicious apps, revoke Accessibility/Device Admin permissions, "
                    "and run a full OS security update and malware scan."
                ),
                priority="high" if cat == "remote_access_scam" else "medium",
                category="device_security",
                steps=(
                    "Check Settings -> Apps for unfamiliar apps or recently installed APKs.",
                    "Revoke Accessibility Service and Notification Access permissions for any non-essential app.",
                    "Update your phone/OS and run Google Play Protect or built-in device security scan.",
                ),
                kshemos_view_key="personal-cyber-hygiene",
                kshemos_tool_label="Open Personal Cyber Hygiene",
            )
        )

    # 6. Follow-up Actions
    templates.append(
        ActionTemplate(
            action_key="follow_up_and_preparedness",
            title="Set Follow-Up Reminder & Complete Cyber Preparedness Review",
            description=(
                "Schedule a follow-up check with your bank/cyber cell and review your long-term "
                "digital safety posture."
            ),
            priority="low",
            category="follow_up_actions",
            steps=(
                "Set a follow-up date in this tracker (e.g., 3–7 days) to check complaint/bank dispute progress.",
                "Warn family members or contacts if your social account or phone number was impersonated.",
                "Generate a Cyber Preparedness Report to strengthen future account and device defenses.",
            ),
            kshemos_view_key="cyber-preparedness-report",
            kshemos_tool_label="Open Cyber Preparedness Report",
        )
    )

    actions: list[dict[str, Any]] = []
    for idx, tpl in enumerate(templates):
        actions.append(
            {
                "action_key": tpl.action_key,
                "title": tpl.title,
                "description": tpl.description,
                "priority": tpl.priority,
                "category": tpl.category,
                "steps": list(tpl.steps),
                "official_resource_label": tpl.official_resource_label,
                "official_resource_url": tpl.official_resource_url,
                "kshemos_view_key": tpl.kshemos_view_key,
                "kshemos_tool_label": tpl.kshemos_tool_label,
                "status": "pending",
                "sort_order": idx,
                "completed_at": None,
            }
        )
    return actions


def compute_journey_metrics(journey: dict[str, Any]) -> dict[str, Any]:
    """Compute progress percentage, action counts, timeline, and latest activity from stored records."""
    actions = journey.get("actions") or []
    notes = journey.get("notes") or []

    total_actions = len(actions)
    completed_actions = sum(1 for a in actions if a.get("status") == "completed")
    in_progress_actions = sum(1 for a in actions if a.get("status") == "in_progress")
    pending_actions = sum(1 for a in actions if a.get("status") == "pending")
    high_priority_total = sum(1 for a in actions if a.get("priority") in {"critical", "high"})
    high_priority_remaining = sum(
        1
        for a in actions
        if a.get("priority") in {"critical", "high"} and a.get("status") != "completed"
    )
    progress_percentage = (
        int(round((completed_actions / total_actions) * 100)) if total_actions > 0 else 0
    )

    timeline: list[dict[str, Any]] = [
        {
            "event_type": "journey_created",
            "title": "Recovery journey started",
            "detail": f"Category: {INCIDENT_CATEGORIES.get(journey.get('incident_category', ''), {}).get('label', journey.get('incident_category', ''))}",
            "timestamp": journey.get("created_at"),
        }
    ]

    for action in actions:
        if action.get("status") == "completed" and action.get("completed_at"):
            timeline.append(
                {
                    "event_type": "action_completed",
                    "title": f"Completed: {action.get('title')}",
                    "detail": ACTION_CATEGORIES.get(action.get("category", ""), "Recovery Action"),
                    "timestamp": action.get("completed_at"),
                }
            )

    for note in notes:
        timeline.append(
            {
                "event_type": "note_added",
                "title": "Follow-up note added",
                "detail": note.get("note_text", ""),
                "timestamp": note.get("created_at"),
            }
        )

    timeline.sort(key=lambda ev: str(ev.get("timestamp") or ""), reverse=True)
    latest_activity = timeline[0] if timeline else None

    return {
        "total_actions": total_actions,
        "completed_actions": completed_actions,
        "in_progress_actions": in_progress_actions,
        "pending_actions": pending_actions,
        "high_priority_actions": high_priority_total,
        "high_priority_remaining": high_priority_remaining,
        "progress_percentage": progress_percentage,
        "timeline": timeline,
        "latest_activity": latest_activity,
    }
