const MMI_CODE_RULES = [
    {
        pattern: /^\*\*21\*([+\d\s\-()]+)#$/,
        code_family: "**21*",
        risk_level: "critical",
        risk_score: 95,
        action: "Unconditional Call Forwarding (ALL Incoming Calls)",
        effect:
            "Silently diverts every incoming voice call—including bank OTP calls and family calls—to the attacker's number without ringing your phone.",
        cancel_code: "##21#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*21\*([+\d\s\-()]+)#$/,
        code_family: "*21*",
        risk_level: "critical",
        risk_score: 92,
        action: "Activate Unconditional Call Forwarding",
        effect:
            "Forwards all incoming calls immediately to the specified external number.",
        cancel_code: "##21#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*401\*([+\d\s\-()]+)#$/,
        code_family: "*401*",
        risk_level: "critical",
        risk_score: 95,
        action: "Jio Unconditional Call Forwarding",
        effect:
            "Used by scammers targeting Reliance Jio subscribers to intercept incoming voice OTPs and verification calls.",
        cancel_code: "*402",
        master_reset: "##002#",
    },
    {
        pattern: /^\*\*67\*([+\d\s\-()]+)#$/,
        code_family: "**67*",
        risk_level: "high",
        risk_score: 82,
        action: "Forward Calls When Busy",
        effect:
            "Whenever you are already on a call (or reject a call), incoming OTP calls are rerouted to the attacker's line.",
        cancel_code: "##67#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*\*61\*([+\d\s\-()]+)(?:\*\d+)?#$/,
        code_family: "**61*",
        risk_level: "high",
        risk_score: 80,
        action: "Forward Calls When Unanswered",
        effect:
            "Unanswered calls after a short timeout are redirected to the target number.",
        cancel_code: "##61#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*\*62\*([+\d\s\-()]+)#$/,
        code_family: "**62*",
        risk_level: "high",
        risk_score: 80,
        action: "Forward Calls When Unreachable / Switched Off",
        effect:
            "If your phone loses signal or is off, incoming calls forward to the attacker's number.",
        cancel_code: "##62#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*\*004\*([+\d\s\-()]+)#$/,
        code_family: "**004*",
        risk_level: "critical",
        risk_score: 90,
        action: "Activate All Conditional Call Forwarding",
        effect:
            "Simultaneously diverts Busy, Unanswered, and Unreachable calls to an external number.",
        cancel_code: "##004#",
        master_reset: "##002#",
    },
    {
        pattern: /^\*403\*([+\d\s\-()]+)#$/,
        code_family: "*403*",
        risk_level: "high",
        risk_score: 85,
        action: "Jio Forward When Busy",
        effect:
            "Diverts incoming calls on Jio SIMs to an external number while your line is engaged.",
        cancel_code: "*404",
        master_reset: "##002#",
    },
    {
        pattern: /^\*405\*([+\d\s\-()]+)#$/,
        code_family: "*405*",
        risk_level: "high",
        risk_score: 85,
        action: "Jio Forward When Unanswered",
        effect:
            "Diverts missed calls on Jio SIMs to the specified target number.",
        cancel_code: "*406",
        master_reset: "##002#",
    },
    {
        pattern: /^\*409\*([+\d\s\-()]+)#$/,
        code_family: "*409*",
        risk_level: "high",
        risk_score: 85,
        action: "Jio Forward When Unreachable",
        effect:
            "Diverts calls when your Jio SIM is out of network coverage.",
        cancel_code: "*410",
        master_reset: "##002#",
    },
];

export const SAFE_INSPECTION_CODES = {
    "*#21#":
        "Checks current Unconditional Call Forwarding status (safe read-only query).",
    "*#67#":
        "Checks Call Forwarding When Busy status (safe read-only query).",
    "*#61#":
        "Checks Call Forwarding When Unanswered status (safe read-only query).",
    "*#62#":
        "Checks Call Forwarding When Unreachable status (safe read-only query).",
    "##002#":
        "Master Cancellation Code: Eraser for ALL call forwarding rules on GSM carriers.",
    "##21#": "Cancels Unconditional Call Forwarding.",
    "##67#": "Cancels Call Forwarding When Busy.",
    "##61#": "Cancels Call Forwarding When Unanswered.",
    "##62#": "Cancels Call Forwarding When Unreachable.",
    "*402": "Cancels Jio Unconditional Call Forwarding.",
    "*413": "Cancels ALL Jio Call Forwarding rules.",
    "*#06#": "Displays device IMEI hardware serial number (safe read-only query).",
};

export const HIJACK_PREVENTION_CHECKLIST = [
    "Dial ##002# immediately to erase all active GSM call-forwarding rules (and *413 on Reliance Jio).",
    "Dial *#21# afterwards to confirm 'Call Forwarding: Not Forwarded' for Voice and SMS.",
    "Do NOT dial any string starting with *21*, **21*, *401*, **67*, or **62* read to you by a caller or delivery agent.",
    "Enable a 6-digit SIM Lock PIN inside Settings -> Security so stolen SIMs cannot be abused in another phone.",
    "Turn on Two-Step Verification in WhatsApp so intercepted SMS OTPs cannot hijack your messaging account.",
];

export const SAMPLE_MMI_CODES = [
    { label: "Fake Delivery *401* Hijack (Jio)", code: "*401*9820441190#", carrier: "jio" },
    { label: "Unconditional **21* Divert", code: "**21*+919876543210#", carrier: "airtel" },
    { label: "Safe Master Reset (##002#)", code: "##002#", carrier: "generic" },
];

export function analyzeMmiCodeLocally(rawCode, carrier = "generic") {
    const cleaned = String(rawCode || "").trim().replace(/\s+/g, "");
    if (!cleaned) {
        throw new Error("Enter a USSD/MMI dialer string to inspect.");
    }

    const carrierKey = String(carrier || "generic").trim().toLowerCase();

    if (cleaned in SAFE_INSPECTION_CODES) {
        return {
            raw_input: String(rawCode).trim(),
            normalized_code: cleaned,
            risk_score: 0,
            risk_level: "safe",
            verdict: "safe_utility_or_cancel_code",
            action_summary: SAFE_INSPECTION_CODES[cleaned],
            side_effect:
                "No external diversion activated. This is a read-only check or cancellation code.",
            extracted_target_number: null,
            recommended_cancel_code: carrierKey === "jio" ? "*413" : "##002#",
            master_reset_code: "##002#",
            checklist: HIJACK_PREVENTION_CHECKLIST,
        };
    }

    for (const rule of MMI_CODE_RULES) {
        const match = cleaned.match(rule.pattern);
        if (match) {
            let cancelCode = rule.cancel_code;
            if (
                carrierKey === "jio" &&
                (rule.code_family === "**21*" || rule.code_family === "*21*")
            ) {
                cancelCode = "*413 (or ##002#)";
            }
            return {
                raw_input: String(rawCode).trim(),
                normalized_code: cleaned,
                risk_score: rule.risk_score,
                risk_level: rule.risk_level,
                verdict: "dangerous_call_forwarding_hijack",
                action_summary: rule.action,
                side_effect: rule.effect,
                extracted_target_number: match[1],
                recommended_cancel_code: cancelCode,
                master_reset_code: rule.master_reset,
                checklist: HIJACK_PREVENTION_CHECKLIST,
            };
        }
    }

    if (cleaned.startsWith("*") && cleaned.endsWith("#")) {
        return {
            raw_input: String(rawCode).trim(),
            normalized_code: cleaned,
            risk_score: 45,
            risk_level: "medium",
            verdict: "unrecognized_mmi_service_code",
            action_summary: "Unrecognized Carrier / MMI Service Command",
            side_effect:
                "This string executes a network-level setting change. Do not dial unless initiated by you from an official carrier manual.",
            extracted_target_number: null,
            recommended_cancel_code: carrierKey === "jio" ? "*413" : "##002#",
            master_reset_code: "##002#",
            checklist: HIJACK_PREVENTION_CHECKLIST,
        };
    }

    return {
        raw_input: String(rawCode).trim(),
        normalized_code: cleaned,
        risk_score: 10,
        risk_level: "low",
        verdict: "not_a_forwarding_code",
        action_summary: "Standard Number or Non-MMI String",
        side_effect: "Does not match GSM/Jio call-forwarding MMI syntax.",
        extracted_target_number: null,
        recommended_cancel_code: carrierKey === "jio" ? "*413" : "##002#",
        master_reset_code: "##002#",
        checklist: HIJACK_PREVENTION_CHECKLIST,
    };
}