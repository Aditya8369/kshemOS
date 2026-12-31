from datetime import datetime, timezone
from html import escape
import re
from uuid import uuid4

IMEI_DIGITS_PATTERN = re.compile(r"^\d{15}$")
PHONE_PATTERN = re.compile(r"^(?:\+?91[\s\-]?)?0?([6-9]\d{9})$")

CEIR_PORTALS = {
    "ceir_block": "https://www.ceir.gov.in/Request/CeirUserBlockRequestDirect.jsp",
    "sanchar_saathi": "https://sancharsaathi.gov.in",
    "tafcop_sim_check": "https://tafcop.sancharsaathi.gov.in",
    "ceir_unblock": "https://www.ceir.gov.in/Request/CeirUserUnblockRequestDirect.jsp",
    "cybercrime_portal": "https://cybercrime.gov.in",
    "helpline": "1930",
}

CEIR_SUBMISSION_CHECKLIST = [
    "Block the lost/stolen SIM card with your telecom operator immediately and obtain a duplicate SIM on the same number (required to receive the CEIR OTP).",
    "File a Police Lost Report / e-FIR (e.g., Lost Report / NCR) and save the complaint number plus digital copy/PDF.",
    "Gather the 15-digit IMEI 1 (and IMEI 2 for dual-SIM phones) from the original box, purchase invoice, or Google Find My Device.",
    "Submit the block request directly on ceir.gov.in / Sanchar Saathi with the invoice copy, police report copy, and ID proof.",
    "Check all active mobile connections linked to your name on TAFCOP (tafcop.sancharsaathi.gov.in) and report any unrecognized SIMs.",
    "Save the generated CEIR Request ID safely — you will need it later to track status or unblock the device if recovered.",
]


def _clean_digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def validate_imei_luhn(imei_raw: str) -> dict:
    cleaned = _clean_digits(imei_raw)
    if not cleaned:
        return {
            "provided": False,
            "imei": None,
            "length_ok": False,
            "luhn_valid": False,
            "tac": None,
            "check_digit": None,
            "note": "No IMEI provided.",
        }

    if not IMEI_DIGITS_PATTERN.match(cleaned):
        return {
            "provided": True,
            "imei": cleaned,
            "length_ok": False,
            "luhn_valid": False,
            "tac": cleaned[:8] if len(cleaned) >= 8 else None,
            "check_digit": None,
            "note": f"IMEI must be exactly 15 numeric digits (found {len(cleaned)}).",
        }

    total = 0
    for idx, ch in enumerate(cleaned[:14]):
        digit = int(ch)
        if idx % 2 == 1:
            doubled = digit * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += digit

    expected_check = (10 - (total % 10)) % 10
    actual_check = int(cleaned[14])
    is_valid = expected_check == actual_check

    return {
        "provided": True,
        "imei": cleaned,
        "length_ok": True,
        "luhn_valid": is_valid,
        "tac": cleaned[:8],
        "check_digit": actual_check,
        "expected_check_digit": expected_check,
        "note": (
            "Valid 15-digit IMEI (Luhn checksum passed)."
            if is_valid
            else f"Invalid Luhn checksum (expected final digit {expected_check}, found {actual_check}). Check the phone box or invoice carefully."
        ),
    }


def _normalize_mobile(raw_phone: str) -> str:
    cleaned = re.sub(r"[\s\-]", "", (raw_phone or "").strip())
    match = PHONE_PATTERN.match(cleaned)
    return match.group(1) if match else _clean_digits(cleaned)[-10:]


def _format_police_ref(station: str, state: str, complaint_no: str, complaint_date: str) -> dict:
    clean_no = (complaint_no or "").strip().upper()
    clean_station = (station or "").strip()
    clean_state = (state or "Maharashtra").strip()
    clean_date = (complaint_date or "").strip()
    formatted_ref = (
        f"{clean_state.upper()[:2]}-{clean_no}"
        if clean_no and not clean_no.startswith(f"{clean_state.upper()[:2]}-")
        else clean_no
    )
    return {
        "state": clean_state,
        "police_station": clean_station or "Unspecified Police Station",
        "complaint_number": clean_no or "PENDING-FIR",
        "complaint_date": clean_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "normalized_ref": formatted_ref or "PENDING-FIR",
    }


def prepare_ceir_block_request(
    owner_name: str = "",
    mobile_number_1: str = "",
    mobile_number_2: str = "",
    imei_1: str = "",
    imei_2: str = "",
    device_brand: str = "",
    device_model: str = "",
    lost_date: str = "",
    lost_place: str = "",
    state: str = "Maharashtra",
    district: str = "",
    police_station: str = "",
    police_complaint_no: str = "",
    police_complaint_date: str = "",
    has_invoice: bool = True,
    has_duplicate_sim_otp: bool = False,
    contact_email: str = "",
) -> dict:
    imei1_check = validate_imei_luhn(imei_1)
    imei2_check = validate_imei_luhn(imei_2) if (imei_2 or "").strip() else None

    if not imei1_check["provided"]:
        raise ValueError("Primary 15-digit IMEI 1 is required to prepare a CEIR block request.")

    warnings = []
    if not imei1_check["luhn_valid"]:
        warnings.append(f"IMEI 1 failed validation: {imei1_check['note']}")
    if imei2_check and not imei2_check["luhn_valid"]:
        warnings.append(f"IMEI 2 failed validation: {imei2_check['note']}")

    norm_mob1 = _normalize_mobile(mobile_number_1)
    norm_mob2 = _normalize_mobile(mobile_number_2) if (mobile_number_2 or "").strip() else ""

    if len(norm_mob1) != 10:
        warnings.append("Primary lost mobile number should be a valid 10-digit Indian mobile number.")
    if not has_duplicate_sim_otp:
        warnings.append("Obtain a duplicate SIM for the lost number so you can receive the CEIR verification OTP.")
    if not has_invoice:
        warnings.append("Locate the purchase invoice or box photo — CEIR typically requires proof of ownership.")
    if not (police_complaint_no or "").strip():
        warnings.append("File a Police Lost Report / e-FIR before submitting on ceir.gov.in.")

    police_ref = _format_police_ref(
        station=police_station,
        state=state,
        complaint_no=police_complaint_no,
        complaint_date=police_complaint_date,
    )

    now = datetime.now(timezone.utc)
    packet_id = f"CEIR-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}"

    ceir_payload = {
        "device_information": {
            "mobile_number_1": norm_mob1 or None,
            "mobile_number_2": norm_mob2 or None,
            "imei_1": imei1_check["imei"],
            "imei_2": imei2_check["imei"] if imei2_check else None,
            "device_brand": (device_brand or "Unspecified").strip(),
            "device_model": (device_model or "Unspecified").strip(),
            "purchase_invoice_ready": bool(has_invoice),
        },
        "lost_information": {
            "lost_place": (lost_place or "Unspecified").strip(),
            "lost_date": (lost_date or now.strftime("%Y-%m-%d")).strip(),
            "state": police_ref["state"],
            "district": (district or "Unspecified").strip(),
            "police_station": police_ref["police_station"],
            "police_complaint_no": police_ref["complaint_number"],
            "police_complaint_ref": police_ref["normalized_ref"],
        },
        "owner_information": {
            "owner_name": (owner_name or "Device Owner").strip(),
            "contact_email": (contact_email or "").strip() or None,
            "otp_mobile_ready": bool(has_duplicate_sim_otp),
        },
    }

    plain_lines = [
        f"SANCHAR SAATHI / CEIR IMEI BLOCK REQUEST PACKET — REF: {packet_id}",
        f"GENERATED (UTC): {now.isoformat()}",
        f"SUBMIT AT: {CEIR_PORTALS['ceir_block']}",
        f"CHECK LINKED SIMs (TAFCOP): {CEIR_PORTALS['tafcop_sim_check']}",
        "",
        "1. DEVICE INFORMATION",
        f"   Owner Name: {ceir_payload['owner_information']['owner_name']}",
        f"   Brand / Model: {ceir_payload['device_information']['device_brand']} {ceir_payload['device_information']['device_model']}",
        f"   IMEI 1: {imei1_check['imei']} ({'LUHN VALID' if imei1_check['luhn_valid'] else 'INVALID CHECKSUM'})",
        f"   IMEI 2: {imei2_check['imei'] if imei2_check else 'Not provided'}",
        f"   Lost Mobile 1: +91-{norm_mob1 or 'N/A'} | Mobile 2: {f'+91-{norm_mob2}' if norm_mob2 else 'N/A'}",
        "",
        "2. LOST / STOLEN & POLICE REPORT DETAILS",
        f"   Lost Date / Place: {ceir_payload['lost_information']['lost_date']} — {ceir_payload['lost_information']['lost_place']}",
        f"   State / District: {police_ref['state']} / {ceir_payload['lost_information']['district']}",
        f"   Police Station: {police_ref['police_station']}",
        f"   Complaint / e-FIR No.: {police_ref['complaint_number']} (Normalized Ref: {police_ref['normalized_ref']})",
        "",
        "3. READINESS WARNINGS",
        *([f"   - {w}" for w in warnings] or ["   - All core CEIR fields look ready for submission."]),
        "",
        "4. NOTE ON PRIVACY",
        "   - Upload ID proof directly on the official ceir.gov.in portal only. Do not store sensitive ID digits in plain-text packets.",
    ]

    plain_text = "\n".join(plain_lines)

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>CEIR IMEI Block Packet — {escape(packet_id)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 900px; margin: 28px auto; padding: 24px; line-height: 1.45; }}
  .head {{ border-bottom: 2px solid #0f172a; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ display: inline-block; background: #e0f2fe; color: #075985; font-weight: 700; padding: 3px 10px; border-radius: 4px; font-size: 12px; }}
  pre {{ white-space: pre-wrap; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; font-size: 12px; }}
</style>
</head>
<body>
  <div class="head">
    <span class="badge">SANCHAR SAATHI / CEIR BLOCK PREPARATION PACKET</span>
    <h1>Lost/Stolen Phone IMEI Block Request ({escape(packet_id)})</h1>
    <div><strong>Official Portal:</strong> <code>{escape(CEIR_PORTALS['ceir_block'])}</code></div>
  </div>
  <pre>{escape(plain_text)}</pre>
</body>
</html>"""

    return {
        "packet_id": packet_id,
        "generated_at": now.isoformat(),
        "ready_to_submit": len(warnings) == 0,
        "imei_1_check": imei1_check,
        "imei_2_check": imei2_check,
        "police_reference": police_ref,
        "warnings": warnings,
        "ceir_payload": ceir_payload,
        "portals": CEIR_PORTALS,
        "checklist": CEIR_SUBMISSION_CHECKLIST,
        "exports": {
            "plain_text": plain_text,
            "html": html,
        },
    }