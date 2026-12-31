import re
import unicodedata
from urllib.parse import unquote

_EMBEDDED_MMI_RE = re.compile(
    r"(?:\*{1,2}(?:21|67|61|62|004|401|403|405|409)\*[+\d\s\-()]+(?:\*\d{1,3}){0,2}#)"
)


def _normalize_mmi_input(raw_code: str) -> str:
    text = unicodedata.normalize("NFKC", raw_code or "").strip()
    text = unquote(text)
    if text.lower().startswith("tel:"):
        text = text[4:]
    return re.sub(r"\s+", "", text)


def _classify_target_number(target: str) -> str:
    digits = re.sub(r"\D", "", target or "")
    if not digits or len(digits) < 6:
        return "short_or_malformed"
    if len(digits) == 10 and digits[0] in "6789":
        return "indian_mobile"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return "indian_mobile"
    if target.strip().startswith("+") or len(digits) > 10:
        return "international"
    return "domestic_or_other"


def extract_embedded_mmi_codes(text: str) -> list[str]:
    """Extract dangerous MMI/USSD call-forwarding activation strings embedded inside text."""
    normalized = unicodedata.normalize("NFKC", unquote(text or ""))
    if normalized.lower().startswith("tel:"):
        normalized = normalized[4:]
    return [re.sub(r"\s+", "", m.group(0)) for m in _EMBEDDED_MMI_RE.finditer(normalized)]

MMI_CODE_RULES = [
    {
        "pattern": re.compile(r"^\*\*21\*([+\d\s\-()]+)#$"),
        "code_family": "**21*",
        "risk_level": "critical",
        "risk_score": 95,
        "action": "Unconditional Call Forwarding (ALL Incoming Calls)",
        "effect": "Silently diverts every incoming voice call—including bank OTP calls and family calls—to the attacker's number without ringing your phone.",
        "cancel_code": "##21#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*21\*([+\d\s\-()]+)#$"),
        "code_family": "*21*",
        "risk_level": "critical",
        "risk_score": 92,
        "action": "Activate Unconditional Call Forwarding",
        "effect": "Forwards all incoming calls immediately to the specified external number.",
        "cancel_code": "##21#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*401\*([+\d\s\-()]+)#$"),
        "code_family": "*401*",
        "risk_level": "critical",
        "risk_score": 95,
        "action": "Jio Unconditional Call Forwarding",
        "effect": "Used by scammers targeting Reliance Jio subscribers to intercept incoming voice OTPs and verification calls.",
        "cancel_code": "*402",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*\*67\*([+\d\s\-()]+)#$"),
        "code_family": "**67*",
        "risk_level": "high",
        "risk_score": 82,
        "action": "Forward Calls When Busy",
        "effect": "Whenever you are already on a call (or reject a call), incoming OTP calls are rerouted to the attacker's line.",
        "cancel_code": "##67#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*\*61\*([+\d\s\-()]+)(?:\*\d{1,3}){0,2}#$"),
        "code_family": "**61*",
        "risk_level": "high",
        "risk_score": 80,
        "action": "Forward Calls When Unanswered",
        "effect": "Unanswered calls after a short timeout are redirected to the target number.",
        "cancel_code": "##61#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*\*62\*([+\d\s\-()]+)#$"),
        "code_family": "**62*",
        "risk_level": "high",
        "risk_score": 80,
        "action": "Forward Calls When Unreachable / Switched Off",
        "effect": "If your phone loses signal or is off, incoming calls forward to the attacker's number.",
        "cancel_code": "##62#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*\*004\*([+\d\s\-()]+)#$"),
        "code_family": "**004*",
        "risk_level": "critical",
        "risk_score": 90,
        "action": "Activate All Conditional Call Forwarding",
        "effect": "Simultaneously diverts Busy, Unanswered, and Unreachable calls to an external number.",
        "cancel_code": "##004#",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*403\*([+\d\s\-()]+)#$"),
        "code_family": "*403*",
        "risk_level": "high",
        "risk_score": 85,
        "action": "Jio Forward When Busy",
        "effect": "Diverts incoming calls on Jio SIMs to an external number while your line is engaged.",
        "cancel_code": "*404",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*405\*([+\d\s\-()]+)#$"),
        "code_family": "*405*",
        "risk_level": "high",
        "risk_score": 85,
        "action": "Jio Forward When Unanswered",
        "effect": "Diverts missed calls on Jio SIMs to the specified target number.",
        "cancel_code": "*406",
        "master_reset": "##002#",
    },
    {
        "pattern": re.compile(r"^\*409\*([+\d\s\-()]+)#$"),
        "code_family": "*409*",
        "risk_level": "high",
        "risk_score": 85,
        "action": "Jio Forward When Unreachable",
        "effect": "Diverts calls when your Jio SIM is out of network coverage.",
        "cancel_code": "*410",
        "master_reset": "##002#",
    },
]

SAFE_INSPECTION_CODES = {
    "*#21#": "Checks current Unconditional Call Forwarding status (safe read-only query).",
    "*#67#": "Checks Call Forwarding When Busy status (safe read-only query).",
    "*#61#": "Checks Call Forwarding When Unanswered status (safe read-only query).",
    "*#62#": "Checks Call Forwarding When Unreachable status (safe read-only query).",
    "##002#": "Master Cancellation Code: Eraser for ALL call forwarding rules on GSM carriers.",
    "##21#": "Cancels Unconditional Call Forwarding.",
    "##67#": "Cancels Call Forwarding When Busy.",
    "##61#": "Cancels Call Forwarding When Unanswered.",
    "##62#": "Cancels Call Forwarding When Unreachable.",
    "*402": "Cancels Jio Unconditional Call Forwarding.",
    "*413": "Cancels ALL Jio Call Forwarding rules.",
    "*#06#": "Displays device IMEI hardware serial number (safe read-only query).",
}

HIJACK_PREVENTION_CHECKLIST = [
    "Dial ##002# immediately to erase all active GSM call-forwarding rules (and *413 on Reliance Jio).",
    "Dial *#21# afterwards to confirm 'Call Forwarding: Not Forwarded' for Voice and SMS.",
    "Do NOT dial any string starting with *21*, **21*, *401*, **67*, or **62* read to you by a caller or delivery agent.",
    "Enable a 6-digit SIM Lock PIN inside Settings -> Security so stolen SIMs cannot be abused in another phone.",
    "Turn on Two-Step Verification in WhatsApp so intercepted SMS OTPs cannot hijack your messaging account.",
]


def analyze_mmi_dialer_string(raw_code: str, carrier: str = "generic") -> dict:
    cleaned = _normalize_mmi_input(raw_code)
    if not cleaned:
        raise ValueError("Provide a USSD/MMI dialer string to inspect.")

    carrier_key = (carrier or "generic").strip().lower()

    if cleaned in SAFE_INSPECTION_CODES:
        return {
            "raw_input": raw_code.strip(),
            "normalized_code": cleaned,
            "risk_score": 0,
            "risk_level": "safe",
            "verdict": "safe_utility_or_cancel_code",
            "action_summary": SAFE_INSPECTION_CODES[cleaned],
            "side_effect": "No external diversion activated. This is a read-only check or cancellation code.",
            "extracted_target_number": None,
            "target_classification": None,
            "recommended_cancel_code": "##002#" if carrier_key != "jio" else "*413",
            "checklist": HIJACK_PREVENTION_CHECKLIST,
        }

    candidates = [cleaned] + [c for c in extract_embedded_mmi_codes(cleaned) if c != cleaned]
    for candidate in candidates:
        for rule in MMI_CODE_RULES:
            match = rule["pattern"].match(candidate)
            if match:
                target = match.group(1)
                cancel_code = rule["cancel_code"]
                if carrier_key == "jio" and rule["code_family"] in {"**21*", "*21*"}:
                    cancel_code = "*413 (or ##002#)"

                return {
                    "raw_input": raw_code.strip(),
                    "normalized_code": candidate,
                    "risk_score": rule["risk_score"],
                    "risk_level": rule["risk_level"],
                    "verdict": "dangerous_call_forwarding_hijack",
                    "action_summary": rule["action"],
                    "side_effect": rule["effect"],
                    "extracted_target_number": target,
                    "target_classification": _classify_target_number(target),
                    "recommended_cancel_code": cancel_code,
                    "master_reset_code": rule["master_reset"],
                    "checklist": HIJACK_PREVENTION_CHECKLIST,
                }

    if cleaned.startswith("*") and cleaned.endswith("#"):
        return {
            "raw_input": raw_code.strip(),
            "normalized_code": cleaned,
            "risk_score": 45,
            "risk_level": "medium",
            "verdict": "unrecognized_mmi_service_code",
            "action_summary": "Unrecognized Carrier / MMI Service Command",
            "side_effect": "This string executes a network-level setting change. Do not dial unless initiated by you from an official carrier manual.",
            "extracted_target_number": None,
            "recommended_cancel_code": "##002#" if carrier_key != "jio" else "*413",
            "master_reset_code": "##002#",
            "checklist": HIJACK_PREVENTION_CHECKLIST,
        }

    return {
        "raw_input": raw_code.strip(),
        "normalized_code": cleaned,
        "risk_score": 10,
        "risk_level": "low",
        "verdict": "not_a_forwarding_code",
        "action_summary": "Standard Number or Non-MMI String",
        "side_effect": "Does not match GSM/Jio call-forwarding MMI syntax.",
        "extracted_target_number": None,
        "recommended_cancel_code": "##002#" if carrier_key != "jio" else "*413",
        "master_reset_code": "##002#",
        "checklist": HIJACK_PREVENTION_CHECKLIST,
    }