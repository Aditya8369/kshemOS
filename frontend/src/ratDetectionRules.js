export const REMOTE_ACCESS_CATALOG = {
    anydesk: {
        name: "AnyDesk",
        riskWeight: 40,
        revokeSteps: [
            "Close AnyDesk immediately and tap 'Disconnect' on any active session banner.",
            "Open Phone Settings -> Apps -> AnyDesk -> Force Stop & Uninstall.",
            "Disable Accessibility Service permissions granted to AnyDesk Control Service.",
        ],
    },
    teamviewer: {
        name: "TeamViewer / QuickSupport",
        riskWeight: 40,
        revokeSteps: [
            "Close TeamViewer QuickSupport and terminate the active partner ID session.",
            "Open Settings -> Apps -> TeamViewer QuickSupport -> Uninstall.",
            "Check Device Admin Apps in Security Settings and revoke TeamViewer permissions.",
        ],
    },
    quicksupport: {
        name: "TeamViewer QuickSupport",
        riskWeight: 40,
        revokeSteps: [
            "Exit QuickSupport immediately to sever remote screen viewing.",
            "Uninstall QuickSupport from Settings -> Apps.",
        ],
    },
    rustdesk: {
        name: "RustDesk",
        riskWeight: 38,
        revokeSteps: [
            "Stop the RustDesk service from the app home screen.",
            "Uninstall RustDesk and revoke screen-capture / accessibility permissions.",
        ],
    },
    airdroid: {
        name: "AirDroid / AirMirror",
        riskWeight: 36,
        revokeSteps: [
            "Open AirDroid -> Security & Remote Features and toggle off Remote Control.",
            "Uninstall AirDroid and revoke Notification Access permissions.",
        ],
    },
    ultraviewer: {
        name: "UltraViewer",
        riskWeight: 36,
        revokeSteps: [
            "Close UltraViewer from the system tray and uninstall the client.",
        ],
    },
    supremo: {
        name: "Supremo Remote Desktop",
        riskWeight: 35,
        revokeSteps: [
            "Terminate active Supremo session and uninstall the application.",
        ],
    },
    "zoho assist": {
        name: "Zoho Assist",
        riskWeight: 32,
        revokeSteps: [
            "Tap End Session in the Zoho Assist customer bar and uninstall the app.",
        ],
    },
};

const SCREEN_SHARE_CUES = [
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
];

const BANKING_CONCURRENCY_CUES = [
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
];

export const SAMPLE_RAT_SCENARIOS = [
    {
        label: "AnyDesk KYC Support Takeover",
        transcript:
            "Sir, to stop your bank account block, download AnyDesk from Play Store, read me the 9-digit code, tap Start Now on screen share, and open YONO to verify OTP.",
        flags: {
            active_phone_call: true,
            screen_share_prompt_visible: true,
            banking_app_open: true,
            remote_app_installed: true,
            accessibility_granted: false,
        },
    },
    {
        label: "WhatsApp Screen Share Refund Trap",
        transcript:
            "Tap the screen share icon on our WhatsApp call so our refund officer can guide you through PhonePe cashback verification.",
        flags: {
            active_phone_call: true,
            screen_share_prompt_visible: true,
            banking_app_open: false,
            remote_app_installed: false,
            accessibility_granted: false,
        },
    },
    {
        label: "Clean Bank Branch Follow-Up",
        transcript:
            "Your cheque book dispatch is ready at the Bavdhan branch. Please visit with your passbook during banking hours.",
        flags: {
            active_phone_call: false,
            screen_share_prompt_visible: false,
            banking_app_open: false,
            remote_app_installed: false,
            accessibility_granted: false,
        },
    },
];

export function evaluateRatSessionLocally({
    callTranscript = "",
    activePhoneCall = false,
    screenSharePromptVisible = false,
    bankingAppOpen = false,
    remoteAppInstalled = false,
    accessibilityGranted = false,
}) {
    const lowerText = String(callTranscript || "").trim().toLowerCase();

    let riskScore = 0;
    const detectedApps = new Set();
    const signals = [];
    const revocationSteps = [
        "Turn on Airplane Mode or disconnect Wi-Fi / Mobile Data immediately to sever live remote control.",
        "Hang up the active voice or video call before touching any banking or UPI app.",
    ];

    for (const [key, meta] of Object.entries(REMOTE_ACCESS_CATALOG)) {
        if (lowerText.includes(key)) {
            detectedApps.add(meta.name);
            riskScore += meta.riskWeight;
            signals.push({
                code: `RAT_APP_${key.toUpperCase().replace(/\s+/g, "_")}`,
                severity: "critical",
                title: `Remote Access Tool Mentioned: ${meta.name}`,
                detail: `Caller referenced ${meta.name}. Legitimate banks, telecom operators, and police never ask citizens to install remote-control tools.`,
            });
            for (const step of meta.revokeSteps) {
                if (!revocationSteps.includes(step)) {
                    revocationSteps.push(step);
                }
            }
        }
    }

    const matchedScreenCues = [
        ...new Set(SCREEN_SHARE_CUES.filter((cue) => lowerText.includes(cue))),
    ];
    if (matchedScreenCues.length > 0) {
        riskScore += Math.min(30, matchedScreenCues.length * 12);
        signals.push({
            code: "SCREEN_SHARE_COERCION_CUE",
            severity: "high",
            title: "Screen-Share / Permission Coercion Cues",
            detail: `Detected remote-control prompt phrases: ${matchedScreenCues.join(", ")}.`,
        });
    }

    const matchedBankingCues = [
        ...new Set(
            BANKING_CONCURRENCY_CUES.filter((cue) => lowerText.includes(cue))
        ),
    ];
    if (matchedBankingCues.length > 0) {
        riskScore += 20;
        signals.push({
            code: "CREDENTIAL_HARVEST_TRANSCRIPT",
            severity: "high",
            title: "Banking / OTP Interaction Requested During Call",
            detail: `Caller asked to access sensitive payment flows: ${matchedBankingCues.join(", ")}.`,
        });
    }

    if (screenSharePromptVisible) {
        riskScore += 30;
        signals.push({
            code: "ACTIVE_SCREEN_CAST_PROMPT",
            severity: "critical",
            title: "Live Screen-Share / Casting Dialog Active",
            detail:
                "Tapping 'Start Now' exposes all incoming SMS OTPs, UPI PIN prompts, and account balances.",
        });
    }

    if (remoteAppInstalled) {
        riskScore += 25;
        signals.push({
            code: "REMOTE_CLIENT_PRESENT",
            severity: "high",
            title: "Remote Support Client Installed on Device",
            detail:
                "Unattended or active session IDs allow external view/input injection.",
        });
    }

    if (accessibilityGranted) {
        riskScore += 30;
        signals.push({
            code: "ACCESSIBILITY_SERVICE_EXPOSED",
            severity: "critical",
            title: "Android Accessibility / Overlay Permission Enabled",
            detail:
                "Grants full gesture injection and keystroke/screen reading across banking apps.",
        });
    }

    if (
        activePhoneCall &&
        (bankingAppOpen || matchedBankingCues.length > 0)
    ) {
        riskScore += 25;
        signals.push({
            code: "CALL_PLUS_BANKING_CONCURRENCY",
            severity: "critical",
            title: "High-Risk Call + Banking App Concurrency",
            detail:
                "Operating a banking or UPI app while on an active call with an unknown caller is a primary takeover vector.",
        });
    }

    revocationSteps.push(
        "Open Settings -> Security / Privacy -> Accessibility & Device Admin Apps and disable any unknown services.",
        "Call your bank's official helpline from another phone to temporarily freeze netbanking/UPI if any code was shared.",
        "Report the incident and caller number on 1930 or cybercrime.gov.in."
    );

    const clampedScore = Math.min(100, riskScore);
    let riskBand = "low";
    let verdict = "no_rat_indicators";
    let headline = "NO ACTIVE REMOTE ACCESS THREAT DETECTED";

    if (clampedScore >= 70) {
        riskBand = "critical";
        verdict = "active_takeover_threat";
        headline =
            "CRITICAL REMOTE TAKEOVER RISK — DISCONNECT NETWORK & HANG UP IMMEDIATELY";
    } else if (clampedScore >= 40) {
        riskBand = "high";
        verdict = "elevated_rat_coercion";
        headline =
            "HIGH RISK — DO NOT APPROVE SCREEN SHARE OR OPEN BANKING APPS";
    } else if (clampedScore >= 20) {
        riskBand = "medium";
        verdict = "suspicious_support_request";
        headline = "CAUTION — VERIFY SUPPORT CHANNEL INDEPENDENTLY";
    }

    return {
        risk_score: clampedScore,
        risk_band: riskBand,
        verdict,
        headline,
        detected_apps: [...detectedApps].sort(),
        matched_screen_cues: matchedScreenCues,
        matched_banking_cues: matchedBankingCues,
        signals,
        revocation_steps: revocationSteps,
    };
}