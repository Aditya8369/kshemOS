import re

REMOTE_ACCESS_APPS = {
    "anydesk": {
        "name": "AnyDesk",
        "risk_weight": 40,
        "id_pattern": re.compile(r"\b\d{3}\s?\d{3}\s?\d{3,4}\b"),
        "revoke_steps": [
            "Close AnyDesk immediately and tap 'Disconnect' on any active session banner.",
            "Open Phone Settings -> Apps -> AnyDesk -> Force Stop & Uninstall.",
            "Disable Accessibility Service permissions granted to AnyDesk Control Service.",
        ],
    },
    "teamviewer": {
        "name": "TeamViewer / QuickSupport",
        "risk_weight": 40,
        "id_pattern": re.compile(r"\b\d{3}\s?\d{3}\s?\d{3,4}\b"),
        "revoke_steps": [
            "Close TeamViewer QuickSupport and terminate the active partner ID session.",
            "Open Settings -> Apps -> TeamViewer QuickSupport -> Uninstall.",
            "Check Device Admin Apps in Security Settings and revoke TeamViewer permissions.",
        ],
    },
    "quicksupport": {
        "name": "TeamViewer QuickSupport",
        "risk_weight": 40,
        "id_pattern": re.compile(r"\b\d{3}\s?\d{3}\s?\d{3,4}\b"),
        "revoke_steps": [
            "Exit QuickSupport immediately to sever remote screen viewing.",
            "Uninstall QuickSupport from Settings -> Apps.",
        ],
    },
    "rustdesk": {
        "name": "RustDesk",
        "risk_weight": 38,
        "id_pattern": re.compile(r"\b\d{9,10}\b"),
        "revoke_steps": [
            "Stop the RustDesk service from the app home screen.",
            "Uninstall RustDesk and revoke screen-capture / accessibility permissions.",
        ],
    },
    "airdroid": {
        "name": "AirDroid / AirMirror",
        "risk_weight": 36,
        "id_pattern": None,
        "revoke_steps": [
            "Open AirDroid -> Security & Remote Features and toggle off Remote Control.",
            "Uninstall AirDroid and revoke Notification Access permissions.",
        ],
    },
    "ultraviewer": {
        "name": "UltraViewer",
        "risk_weight": 36,
        "id_pattern": None,
        "revoke_steps": [
            "Close UltraViewer from the system tray and uninstall the client.",
        ],
    },
    "supremo": {
        "name": "Supremo Remote Desktop",
        "risk_weight": 35,
        "id_pattern": None,
        "revoke_steps": [
            "Terminate active Supremo session and uninstall the application.",
        ],
    },
    "zoho assist": {
        "name": "Zoho Assist",
        "risk_weight": 32,
        "id_pattern": None,
        "revoke_steps": [
            "Tap End Session in the Zoho Assist customer bar and uninstall the app.",
        ],
    },
}

SCREEN_SHARE_CUES = [
    "share your screen",
    "screen share",
    "start now",
    "start recording or casting",
    "9 digit code",
    "9-digit code",
    "address number",
    "remote support",
    "allow accessibility",
    "install unknown apps",
    "apk",
    "screen mirror",
    "whatsapp screen",
    "skype screen",
]

BANKING_CONCURRENCY_CUES = [
    "open yono",
    "open upi",
    "open gpay",
    "open phonepe",
    "open paytm",
    "netbanking",
    "net banking",
    "check balance",
    "otp",
    "cvv",
    "debit card",
    "upi pin",
    "rtgs",
    "imps",
]


def evaluate_rat_session_risk(
    call_transcript: str = "",
    active_phone_call: bool = False,
    screen_share_prompt_visible: bool = False,
    banking_app_open: bool = False,
    remote_app_installed: bool = False,
    accessibility_granted: bool = False,
) -> dict:
    text = (call_transcript or "").strip()
    lower_text = text.lower()

    risk_score = 0
    detected_apps = []
    signals = []
    revocation_steps = [
        "Turn on Airplane Mode or disconnect Wi-Fi / Mobile Data immediately to sever live remote control.",
        "Hang up the active voice or video call before touching any banking or UPI app.",
    ]

    for key, meta in REMOTE_ACCESS_APPS.items():
        if key in lower_text:
            detected_apps.append(meta["name"])
            risk_score += meta["risk_weight"]
            signals.append(
                {
                    "code": f"RAT_APP_{key.upper().replace(' ', '_')}",
                    "severity": "critical",
                    "title": f"Remote Access Tool Mentioned: {meta['name']}",
                    "detail": (
                        f"Caller referenced {meta['name']}. Legitimate banks, telecom operators, "
                        "and police never ask citizens to install remote-control tools."
                    ),
                }
            )
            for step in meta["revoke_steps"]:
                if step not in revocation_steps:
                    revocation_steps.append(step)

    matched_screen_cues = [cue for cue in SCREEN_SHARE_CUES if cue in lower_text]
    if matched_screen_cues:
        risk_score += min(30, len(matched_screen_cues) * 12)
        signals.append(
            {
                "code": "SCREEN_SHARE_COERCION_CUE",
                "severity": "high",
                "title": "Screen-Share / Permission Coercion Cues",
                "detail": f"Detected remote-control prompt phrases: {', '.join(sorted(set(matched_screen_cues)))}.",
            }
        )

    matched_banking_cues = [
        cue for cue in BANKING_CONCURRENCY_CUES if cue in lower_text
    ]
    if matched_banking_cues:
        risk_score += 20
        signals.append(
            {
                "code": "CREDENTIAL_HARVEST_TRANSCRIPT",
                "severity": "high",
                "title": "Banking / OTP Interaction Requested During Call",
                "detail": f"Caller asked to access sensitive payment flows: {', '.join(sorted(set(matched_banking_cues)))}.",
            }
        )

    if screen_share_prompt_visible:
        risk_score += 30
        signals.append(
            {
                "code": "ACTIVE_SCREEN_CAST_PROMPT",
                "severity": "critical",
                "title": "Live Screen-Share / Casting Dialog Active",
                "detail": "Tapping 'Start Now' exposes all incoming SMS OTPs, UPI PIN prompts, and account balances.",
            }
        )

    if remote_app_installed:
        risk_score += 25
        signals.append(
            {
                "code": "REMOTE_CLIENT_PRESENT",
                "severity": "high",
                "title": "Remote Support Client Installed on Device",
                "detail": "Unattended or active session IDs allow external view/input injection.",
            }
        )

    if accessibility_granted:
        risk_score += 30
        signals.append(
            {
                "code": "ACCESSIBILITY_SERVICE_EXPOSED",
                "severity": "critical",
                "title": "Android Accessibility / Overlay Permission Enabled",
                "detail": "Grants full gesture injection and keystroke/screen reading across banking apps.",
            }
        )

    if active_phone_call and (banking_app_open or bool(matched_banking_cues)):
        risk_score += 25
        signals.append(
            {
                "code": "CALL_PLUS_BANKING_CONCURRENCY",
                "severity": "critical",
                "title": "High-Risk Call + Banking App Concurrency",
                "detail": "Operating a banking or UPI app while on an active call with an unknown caller is a primary takeover vector.",
            }
        )

    revocation_steps.extend(
        [
            "Open Settings -> Security / Privacy -> Accessibility & Device Admin Apps and disable any unknown services.",
            "Call your bank's official helpline from another phone to temporarily freeze netbanking/UPI if any code was shared.",
            "Report the incident and caller number on 1930 or cybercrime.gov.in.",
        ]
    )

    clamped_score = min(100, risk_score)
    if clamped_score >= 70:
        risk_band = "critical"
        verdict = "active_takeover_threat"
        headline = "CRITICAL REMOTE TAKEOVER RISK — DISCONNECT NETWORK & HANG UP IMMEDIATELY"
    elif clamped_score >= 40:
        risk_band = "high"
        verdict = "elevated_rat_coercion"
        headline = "HIGH RISK — DO NOT APPROVE SCREEN SHARE OR OPEN BANKING APPS"
    elif clamped_score >= 20:
        risk_band = "medium"
        verdict = "suspicious_support_request"
        headline = "CAUTION — VERIFY SUPPORT CHANNEL INDEPENDENTLY"
    else:
        risk_band = "low"
        verdict = "no_rat_indicators"
        headline = "NO ACTIVE REMOTE ACCESS THREAT DETECTED"

    return {
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "headline": headline,
        "detected_apps": sorted(set(detected_apps)),
        "matched_screen_cues": sorted(set(matched_screen_cues)),
        "matched_banking_cues": sorted(set(matched_banking_cues)),
        "signals": signals,
        "revocation_steps": revocation_steps,
    }