import re

DLT_HEADER_PATTERN = re.compile(r"^([A-Z]{2})-([A-Z0-9]{6})(?:-([SPTG]))?$", re.I)

OPERATOR_CIRCLE_CODES = {
    "VM": "Vodafone Idea (Maharashtra)",
    "VD": "Vodafone Idea (Delhi)",
    "VK": "Vodafone Idea (Kolkata)",
    "AD": "Airtel (Delhi)",
    "AM": "Airtel (Mumbai)",
    "AX": "Airtel (Pan-India)",
    "JD": "Jio (Delhi)",
    "JM": "Jio (Mumbai)",
    "JX": "Jio (Pan-India)",
    "BP": "BSNL (Punjab)",
    "BM": "BSNL (Maharashtra)",
    "TM": "Tata Teleservices (Mumbai)",
}

DLT_CATEGORY_TAGS = {
    "S": "Service (Implicit/Explicit)",
    "T": "Transactional (OTP / Banking)",
    "G": "Government",
    "P": "Promotional",
}

VERIFIED_SENDER_IDS = {
    "SBIBNK": {"entity": "State Bank of India", "category": "banking"},
    "SBIINB": {"entity": "State Bank of India (NetBanking)", "category": "banking"},
    "SBIUPI": {"entity": "State Bank of India (UPI)", "category": "banking"},
    "HDFCBK": {"entity": "HDFC Bank", "category": "banking"},
    "ICICIB": {"entity": "ICICI Bank", "category": "banking"},
    "AXISBK": {"entity": "Axis Bank", "category": "banking"},
    "KOTAKB": {"entity": "Kotak Mahindra Bank", "category": "banking"},
    "PNBSMS": {"entity": "Punjab National Bank", "category": "banking"},
    "BOBTXN": {"entity": "Bank of Baroda", "category": "banking"},
    "CANBNK": {"entity": "Canara Bank", "category": "banking"},
    "RBISAY": {"entity": "Reserve Bank of India", "category": "regulator"},
    "UIDAIK": {"entity": "UIDAI (Aadhaar)", "category": "government"},
    "EPFOHO": {"entity": "Employees' Provident Fund Organisation", "category": "government"},
    "ITDCPC": {"entity": "Income Tax Department", "category": "government"},
    "VAAHAN": {"entity": "MoRTH / Parivahan", "category": "government"},
    "I4CMHA": {"entity": "Indian Cyber Crime Coordination Centre (I4C)", "category": "government"},
    "CYBERP": {"entity": "Cyber Crime Helpline 1930", "category": "government"},
}

HOMOGLYPH_NORM = str.maketrans(
    {
        "0": "O",
        "1": "I",
        "3": "E",
        "4": "A",
        "5": "S",
        "7": "T",
        "8": "B",
    }
)

HIGH_RISK_ISD_PREFIXES = {
    "+92": "Pakistan (+92) — high-frequency impersonation gateway for fake CBI/Customs calls",
    "+44": "United Kingdom (+44) — virtual VoIP DID commonly rented for digital arrest calls",
    "+1": "North America (+1) — virtual VoIP trunk frequently spoofed as Indian officials",
    "+855": "Cambodia (+855) — documented cyber-scam compound origin",
    "+95": "Myanmar (+95) — documented cyber-scam compound origin",
    "+856": "Laos (+856) — documented cyber-scam compound origin",
    "+971": "UAE (+971) — international gateway used in courier/customs lures",
    "+60": "Malaysia (+60) — international VoIP relay prefix",
}


def inspect_dlt_sms_header(sender_id: str, claimed_entity: str = "") -> dict:
    raw = (sender_id or "").strip().upper()
    if not raw:
        return {
            "provided": False,
            "is_valid_dlt_syntax": False,
            "risk_score": 0,
            "flags": [],
        }

    flags = []
    score = 0
    match = DLT_HEADER_PATTERN.match(raw)

    if re.match(r"^(?:\+91|91)?[6-9]\d{9}$", raw.replace(" ", "").replace("-", "")):
        score += 45
        flags.append(
            {
                "code": "PERSONAL_10DIGIT_MOBILE_SENDER",
                "severity": "critical",
                "title": "10-Digit Personal Mobile Number Used as Institutional SMS Sender",
                "detail": f"Sender '{raw}' is a personal mobile number. Banks and government agencies use registered 6-character TRAI DLT headers.",
            }
        )
        return {
            "provided": True,
            "raw_header": raw,
            "is_valid_dlt_syntax": False,
            "operator_circle": None,
            "sender_code": None,
            "service_suffix": None,
            "verified_entity": None,
            "risk_score": score,
            "flags": flags,
        }

    if not match:
        score += 35
        flags.append(
            {
                "code": "NON_CONFORMING_DLT_HEADER",
                "severity": "high",
                "title": "Invalid TRAI DLT Header Structure",
                "detail": f"Header '{raw}' does not match standard XX-YYYYYY or XX-YYYYYY-T/S/G/P format.",
            }
        )
        sender_code = re.sub(r"[^A-Z0-9]", "", raw)[-6:]
        prefix = ""
        suffix = None
    else:
        prefix, sender_code, suffix = match.group(1), match.group(2), match.group(3)
        if prefix not in OPERATOR_CIRCLE_CODES:
            score += 15
            flags.append(
                {
                    "code": "UNRECOGNIZED_OPERATOR_CIRCLE",
                    "severity": "medium",
                    "title": f"Uncommon Operator/Circle Prefix ({prefix})",
                    "detail": f"Prefix '{prefix}' is not in standard Indian telecom circle mappings.",
                }
            )

    verified = VERIFIED_SENDER_IDS.get(sender_code)
    normalized_code = sender_code.translate(HOMOGLYPH_NORM)

    if verified:
        if suffix == "P":
            score += 25
            flags.append(
                {
                    "code": "PROMOTIONAL_SUFFIX_ON_TRANSACTIONAL_ENTITY",
                    "severity": "medium",
                    "title": "Promotional (-P) Suffix on Institutional Header",
                    "detail": "Transactional OTPs and security notices must carry -T or -S, not -P.",
                }
            )
    else:
        spoof_target = None
        for known_code, meta in VERIFIED_SENDER_IDS.items():
            if normalized_code == known_code:
                spoof_target = (known_code, meta["entity"])
                break
            if any(tok in normalized_code for tok in ("SBI", "HDFC", "ICIC", "AXIS", "RBI", "CBI", "UIDA", "EPFO", "TRAI")):
                spoof_target = (known_code, meta["entity"])
                break

        if spoof_target:
            score += 45
            flags.append(
                {
                    "code": "HOMOGLYPH_DLT_SENDER_SPOOF",
                    "severity": "critical",
                    "title": f"Spoofed / Lookalike DLT Sender Code ({sender_code})",
                    "detail": f"Sender code '{sender_code}' mimics official institutional IDs (e.g., {spoof_target[0]} — {spoof_target[1]}).",
                }
            )
        elif claimed_entity.strip():
            score += 25
            flags.append(
                {
                    "code": "UNREGISTERED_SENDER_FOR_CLAIMED_ORG",
                    "severity": "high",
                    "title": "Unrecognized Sender ID for Claimed Institution",
                    "detail": f"Sender '{sender_code}' is not mapped to '{claimed_entity.strip()}' in the institutional registry.",
                }
            )

    return {
        "provided": True,
        "raw_header": raw,
        "is_valid_dlt_syntax": bool(match),
        "operator_circle": OPERATOR_CIRCLE_CODES.get(prefix, prefix or None),
        "sender_code": sender_code,
        "service_suffix": DLT_CATEGORY_TAGS.get(suffix, suffix),
        "verified_entity": verified["entity"] if verified else None,
        "risk_score": min(100, score),
        "flags": flags,
    }


def inspect_caller_number(caller_number: str, claimed_entity: str = "") -> dict:
    raw = (caller_number or "").strip()
    if not raw:
        return {
            "provided": False,
            "risk_score": 0,
            "flags": [],
        }

    compact = re.sub(r"[\s\-().]", "", raw)
    if compact.startswith("00"):
        compact = "+" + compact[2:]

    flags = []
    score = 0
    classification = "standard_domestic"
    origin_note = "Indian Domestic Number (+91)"

    lower_claim = (claimed_entity or "").lower()
    claims_indian_authority = any(
        kw in lower_claim
        for kw in (
            "police",
            "cbi",
            "ed",
            "customs",
            "rbi",
            "court",
            "trai",
            "cyber",
            "sbi",
            "hdfc",
            "icici",
            "bank",
            "income tax",
        )
    )

    matched_isd = None
    for prefix in sorted(HIGH_RISK_ISD_PREFIXES.keys(), key=len, reverse=True):
        if compact.startswith(prefix):
            matched_isd = (prefix, HIGH_RISK_ISD_PREFIXES[prefix])
            break

    if matched_isd:
        classification = "international_voip_gateway"
        origin_note = matched_isd[1]
        score += 45
        flags.append(
            {
                "code": "INTERNATIONAL_VOIP_GATEWAY",
                "severity": "critical",
                "title": f"International / Virtual VoIP Prefix ({matched_isd[0]})",
                "detail": matched_isd[1],
            }
        )
        if claims_indian_authority:
            score += 30
            flags.append(
                {
                    "code": "FOREIGN_CALLER_CLAIMING_INDIAN_AUTHORITY",
                    "severity": "critical",
                    "title": "Foreign Prefix Impersonating Indian Authority / Bank",
                    "detail": f"Caller claims to represent '{claimed_entity}' from an international {matched_isd[0]} line.",
                }
            )
    elif compact.startswith("+") and not compact.startswith("+91"):
        classification = "foreign_isd"
        origin_note = "Non-Indian International Prefix"
        score += 35
        flags.append(
            {
                "code": "NON_INDIAN_ISD_PREFIX",
                "severity": "high",
                "title": "Non-Indian International Caller ID",
                "detail": f"Number '{raw}' originates outside +91.",
            }
        )
    else:
        national = re.sub(r"^(?:\+91|91|0)", "", compact)
        if national.startswith("140"):
            classification = "trai_140_telemarketing"
            origin_note = "TRAI 140-Series Promotional Telemarketing Trunk"
            score += 25
            flags.append(
                {
                    "code": "TRAI_140_TELEMARKETING_SERIES",
                    "severity": "medium",
                    "title": "140-Series Telemarketing Line",
                    "detail": "140-series numbers are promotional telemarketers, never law enforcement or urgent fraud desks.",
                }
            )
        elif national.startswith("160"):
            classification = "trai_160_service_transactional"
            origin_note = "TRAI 160-Series Registered Service / Transactional Voice Line"
            score = 0
        elif re.match(r"^[6-9]\d{9}$", national) and claims_indian_authority:
            classification = "unverified_10digit_mobile"
            origin_note = "10-Digit Personal Mobile Subscriber Line"
            score += 35
            flags.append(
                {
                    "code": "PERSONAL_MOBILE_CLAIMING_OFFICIAL_DESK",
                    "severity": "high",
                    "title": "Personal 10-Digit Mobile Claiming Official / Police Identity",
                    "detail": "Official police stations, CBI, RBI, and bank customer care desks do not initiate official summons or KYC blocks from personal 10-digit mobile numbers.",
                }
            )

    return {
        "provided": True,
        "raw_number": raw,
        "normalized": compact,
        "classification": classification,
        "origin_note": origin_note,
        "risk_score": min(100, score),
        "flags": flags,
    }


def verify_telecom_identity(
    sms_header: str = "",
    caller_number: str = "",
    claimed_entity: str = "",
) -> dict:
    clean_header = (sms_header or "").strip()
    clean_number = (caller_number or "").strip()
    if not clean_header and not clean_number:
        raise ValueError("Provide an SMS DLT header, a caller phone number, or both.")

    header_report = inspect_dlt_sms_header(clean_header, claimed_entity)
    caller_report = inspect_caller_number(clean_number, claimed_entity)

    combined_score = min(
        100,
        max(header_report["risk_score"], caller_report["risk_score"])
        + (15 if header_report["risk_score"] > 0 and caller_report["risk_score"] > 0 else 0),
    )

    all_flags = [*header_report["flags"], *caller_report["flags"]]

    if combined_score >= 65:
        verdict = "spoofed_impersonation_detected"
        recommendation = "CONFIRMED TELECOM SPOOFING INDICATORS. Block sender/caller immediately and report on Sanchar Saathi (Chakshu) / 1930."
    elif combined_score >= 30:
        verdict = "suspicious_unverified_origin"
        recommendation = "Unverified sender/caller origin. Call the official helpline printed on the back of your bank card or official .gov.in portal."
    else:
        verdict = "verified_or_standard_origin"
        recommendation = "Header or prefix matches standard institutional patterns. Still never share OTPs, PINs, or screen access."

    return {
        "risk_score": combined_score,
        "verdict": verdict,
        "recommendation": recommendation,
        "claimed_entity": (claimed_entity or "").strip() or None,
        "sms_header_analysis": header_report,
        "caller_number_analysis": caller_report,
        "flags": all_flags,
    }