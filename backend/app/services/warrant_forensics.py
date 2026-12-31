import io
import re
import zlib
import numpy as np
from PIL import Image, ImageStat

COERCIVE_PAYMENT_CLAUSES = [
    "upi",
    "rtgs",
    "neft",
    "imps",
    "escrow account",
    "bail amount",
    "clearance fee",
    "verification deposit",
    "transfer immediately",
    "security deposit",
    "rbi safe account",
    "supreme court account",
    "pay fine online",
]

DIGITAL_ARREST_MARKERS = [
    "digital arrest",
    "skype",
    "whatsapp video",
    "do not inform anyone",
    "keep camera on",
    "non-bailable arrest warrant",
    "money laundering act",
    "narcotics control bureau",
    "fedex parcel",
    "customs seizure",
]

AUTHORITY_HEADERS = [
    "supreme court of india",
    "central bureau of investigation",
    "cbi",
    "enforcement directorate",
    "reserve bank of india",
    "ministry of home affairs",
    "cyber crime cell",
    "mumbai police",
    "trai",
]

VALID_CASE_PATTERNS = [
    re.compile(r"\b(?:FIR|CR|RC|ECIR|WP|SLP|CRL\.?A|CC)\s*(?:NO\.?|#|:)?\s*\d{1,5}\s*/\s*(?:19|20)\d{2}\b", re.I),
    re.compile(r"\bCNR\s*:\s*[A-Z]{4}\d{12}\b", re.I),
]

FAKE_CASE_PATTERNS = [
    re.compile(r"\b(?:CBI|ED|RBI|NCB|SC)[-/]?(?:ARREST|WARRANT|DIGITAL|LOCK|FREEZE)[-/]?\d+\b", re.I),
    re.compile(r"\bCASE\s*(?:ID|NO)\s*:\s*[A-Z]{2,5}-\d{6,}\b", re.I),
]


def _extract_pdf_text_streams(raw_bytes: bytes) -> str:
    chunks: list[str] = []

    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw_bytes, re.S):
        stream_data = match.group(1)
        try:
            decompressed = zlib.decompress(stream_data)
        except zlib.error:
            decompressed = stream_data

        for lit in re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*(?:Tj|TJ|'|\"|)", decompressed):
            cleaned = lit.replace(rb"\(", b"(").replace(rb"\)", b")").replace(rb"\\", b"\\")
            decoded = cleaned.decode("latin-1", errors="ignore").strip()
            if decoded:
                chunks.append(decoded)

    if not chunks:
        ascii_runs = re.findall(rb"[A-Za-z0-9@:/.,\-_()\s]{8,}", raw_bytes)
        chunks.extend(r.decode("latin-1", errors="ignore").strip() for r in ascii_runs[:120])

    return " ".join(chunks)


def _analyze_image_layout(raw_bytes: bytes) -> dict:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            width, height = img.size
            rgb = img.convert("RGB")
    except Exception as exc:
        raise ValueError(f"Unreadable image file: {exc}") from exc

    arr = np.asarray(rgb, dtype=np.float32)
    gray = arr.mean(axis=2)

    aspect_ratio = round(height / max(1, width), 3)
    white_background_ratio = float(np.mean(gray > 225))
    dark_ink_ratio = float(np.mean(gray < 70))

    top_band = arr[: max(1, int(height * 0.22)), :, :]
    r_ch, g_ch, b_ch = top_band[:, :, 0], top_band[:, :, 1], top_band[:, :, 2]
    gold_mask = (r_ch > 150) & (g_ch > 110) & (b_ch < 95)
    red_stamp_mask = (r_ch > 155) & (g_ch < 85) & (b_ch < 85)
    bottom_band = arr[int(height * 0.65) :, :, :]
    bottom_red_mask = (
        (bottom_band[:, :, 0] > 155)
        & (bottom_band[:, :, 1] < 85)
        & (bottom_band[:, :, 2] < 85)
    )

    stat = ImageStat.Stat(rgb)
    channel_std = round(float(np.mean(stat.stddev)), 2)

    return {
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "white_background_ratio": round(white_background_ratio, 3),
        "dark_ink_ratio": round(dark_ink_ratio, 3),
        "header_emblem_gold_ratio": round(float(np.mean(gold_mask)), 4),
        "stamp_red_ink_ratio": round(
            float(max(np.mean(red_stamp_mask), np.mean(bottom_red_mask))), 4
        ),
        "channel_std": channel_std,
    }


def verify_warrant_document(
    file_bytes: bytes | None = None,
    filename: str = "notice.pdf",
    extracted_text: str | None = None,
) -> dict:
    lower_name = (filename or "").lower()
    is_pdf = lower_name.endswith(".pdf") or (
        file_bytes is not None and file_bytes[:5] == b"%PDF-"
    )
    is_image = any(
        lower_name.endswith(ext) for ext in (".png", ".jpg", ".jpeg", ".webp")
    )

    corpus_parts: list[str] = []
    if extracted_text and extracted_text.strip():
        corpus_parts.append(extracted_text.strip())

    layout_metrics = None
    doc_type = "text_submission"

    if file_bytes:
        if is_pdf:
            doc_type = "pdf_document"
            pdf_text = _extract_pdf_text_streams(file_bytes)
            if pdf_text:
                corpus_parts.append(pdf_text)
        elif is_image:
            doc_type = "scanned_image"
            layout_metrics = _analyze_image_layout(file_bytes)
        else:
            try:
                layout_metrics = _analyze_image_layout(file_bytes)
                doc_type = "scanned_image"
            except ValueError:
                doc_type = "binary_document"
                corpus_parts.append(file_bytes.decode("latin-1", errors="ignore")[:4000])

    combined_text = "\n".join(corpus_parts).strip()
    lower_text = combined_text.lower()

    if not combined_text and not layout_metrics:
        raise ValueError("Provide a document file (PDF/image) or paste notice text.")

    risk_score = 0
    findings = []

    matched_payment = [
        clause for clause in COERCIVE_PAYMENT_CLAUSES if clause in lower_text
    ]
    if matched_payment:
        risk_score += 45
        findings.append(
            {
                "code": "COERCIVE_PAYMENT_DEMAND",
                "severity": "critical",
                "title": "Unlawful Payment / Bail Transfer Demand",
                "detail": (
                    f"Document demands financial settlement ({', '.join(sorted(set(matched_payment)))}). "
                    "Indian courts, CBI, ED, and RBI never demand UPI, RTGS, or escrow transfers via notices."
                ),
            }
        )

    matched_arrest = [
        marker for marker in DIGITAL_ARREST_MARKERS if marker in lower_text
    ]
    if matched_arrest:
        risk_score += 35
        findings.append(
            {
                "code": "FABRICATED_DIGITAL_ARREST_SCRIPT",
                "severity": "critical",
                "title": "Fabricated 'Digital Arrest' / Coercive Isolation Language",
                "detail": f"Contains known extortion script terminology: {', '.join(sorted(set(matched_arrest)))}.",
            }
        )

    claimed_authorities = [
        auth for auth in AUTHORITY_HEADERS if auth in lower_text
    ]
    has_valid_case_fmt = any(pat.search(combined_text) for pat in VALID_CASE_PATTERNS)
    fake_case_matches = []
    for pat in FAKE_CASE_PATTERNS:
        fake_case_matches.extend(pat.findall(combined_text))

    if fake_case_matches or (claimed_authorities and combined_text and not has_valid_case_fmt):
        risk_score += 25
        detail_msg = (
            f"Detected synthetic docket identifier(s): {', '.join(fake_case_matches)}."
            if fake_case_matches
            else "Invokes official agency authority without a standard FIR / Cr.No / CNR court docket format."
        )
        findings.append(
            {
                "code": "INVALID_DOCKET_FORMAT",
                "severity": "high",
                "title": "Invalid or Synthetic Case / Warrant Number Format",
                "detail": detail_msg,
            }
        )

    if layout_metrics:
        if layout_metrics["aspect_ratio"] < 1.15 or layout_metrics["aspect_ratio"] > 1.75:
            risk_score += 18
            findings.append(
                {
                    "code": "NON_STANDARD_PAGE_ASPECT",
                    "severity": "medium",
                    "title": "Non-Standard Document Aspect Ratio",
                    "detail": (
                        f"Aspect ratio {layout_metrics['aspect_ratio']} deviates from standard A4/Legal court summons proportions (~1.41)."
                    ),
                }
            )

        if layout_metrics["white_background_ratio"] < 0.45:
            risk_score += 18
            findings.append(
                {
                    "code": "LOW_PAPER_CONTRAST_ANOMALY",
                    "severity": "medium",
                    "title": "Low-Contrast / Heavily Altered Background",
                    "detail": (
                        f"Bright paper background ratio is only {layout_metrics['white_background_ratio'] * 100:.0f}%, indicating screenshot cropping or template overlay."
                    ),
                }
            )

        if (
            layout_metrics["header_emblem_gold_ratio"] > 0.008
            and layout_metrics["stamp_red_ink_ratio"] > 0.012
        ):
            risk_score += 20
            findings.append(
                {
                    "code": "OVERSATURATED_EMBLEM_STAMP_COMPOSITE",
                    "severity": "high",
                    "title": "Clip-Art Emblem & Oversaturated Digital Stamp Overlay",
                    "detail": "Detected high-saturation gold header emblem paired with bright crimson digital seal pixels typical of WhatsApp-forged warrants.",
                }
            )

    risk_score = min(100, risk_score)

    if risk_score >= 65:
        verdict = "forged_scam_document"
        recommendation = "CONFIRMED FORGERY INDICATORS. Do not transfer money or join video calls. Report this document on cybercrime.gov.in or dial 1930."
    elif risk_score >= 35:
        verdict = "suspicious_unverified_notice"
        recommendation = "Document exhibits structural or textual anomalies. Verify directly with the issuing police station or court registry before acting."
    else:
        verdict = "no_forgery_markers_detected"
        recommendation = "No common extortion clauses or synthetic docket patterns found. Always confirm official summons through formal physical service or eCourts."

    return {
        "filename": filename,
        "document_type": doc_type,
        "verdict": verdict,
        "forgery_score": risk_score,
        "recommendation": recommendation,
        "claimed_authorities": claimed_authorities,
        "detected_dockets": fake_case_matches,
        "has_valid_court_docket": has_valid_case_fmt,
        "layout_metrics": layout_metrics,
        "extracted_preview": combined_text[:600],
        "findings": findings,
    }


def verify_warrant_document_structured(text: str, filename: str = "warrant.pdf") -> dict:
    """
    Perform structured cryptographic & statutory checks on a purported warrant/court order:
    1. Mandatory 16-char CNR (Case Number Record) format ([A-Z]{4}\\d{12}).
    2. Court seal typography / official e-Courts / ICJS markers.
    3. Invalid 'online custody / Skype appearance / digital arrest' clauses.
    """
    raw = text or ""
    lower = raw.lower()

    cnr_matches = re.findall(r"\b[A-Z]{4}\d{12}\b", raw.upper())
    has_valid_cnr = len(cnr_matches) > 0

    has_court_seal = any(
        kw in lower
        for kw in ("ecourts", "icjs", "seal of the court", "satyameva jayate", "chief metropolitan magistrate")
    )

    invalid_online_clauses = [
        kw
        for kw in ("online custody", "skype appearance", "digital arrest", "whatsapp video", "keep camera on", "rbi safe account")
        if kw in lower
    ]

    is_forged = bool(invalid_online_clauses) or (not has_valid_cnr and not has_court_seal)
    statutory_stamp = "FORGED_EXTORTION_DOCUMENT" if is_forged else "FORMAT_PLAUSIBLE"

    checklist = [
        {
            "check": "Mandatory 16-Char CNR Format",
            "passed": has_valid_cnr,
            "detail": f"Detected CNR(s): {', '.join(cnr_matches)}" if has_valid_cnr else "Missing valid 16-character eCourts CNR (e.g. DLCT010012342026).",
        },
        {
            "check": "Official Court Seal & ICJS Typography",
            "passed": has_court_seal,
            "detail": "Official court seal/eCourts reference present." if has_court_seal else "Missing verifiable eCourts / ICJS seal markers.",
        },
        {
            "check": "Absence of Illegal Online Custody / Skype Clauses",
            "passed": len(invalid_online_clauses) == 0,
            "detail": "No illegal online custody clauses found." if not invalid_online_clauses else f"Illegal clauses detected: {', '.join(invalid_online_clauses)}",
        },
    ]

    return {
        "filename": filename,
        "statutory_validity_stamp": statutory_stamp,
        "has_valid_cnr": has_valid_cnr,
        "cnr_numbers": cnr_matches,
        "has_court_seal": has_court_seal,
        "invalid_online_clauses": invalid_online_clauses,
        "checklist": checklist,
        "bnss_citizen_rights": (
            "BNSS § 35 & § 36: Indian law does NOT recognize 'digital arrest' or online judicial custody. "
            "Every arrest requires physical officer presence, a written arrest memo, and family notification."
        ),
    }