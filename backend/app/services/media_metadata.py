import hashlib
import re
import struct

EDITOR_SIGNATURES = [
    ("photoshop", "Adobe Photoshop", "critical", 40, "Commercial image editor commonly used to alter amounts, UTRs, or timestamps."),
    ("adobe", "Adobe Suite", "high", 30, "Adobe software tag present in image metadata."),
    ("canva", "Canva", "high", 32, "Graphic design tool frequently used to fabricate fake receipts and notices."),
    ("snapseed", "Snapseed", "high", 28, "Mobile photo editing application detected."),
    ("picsart", "PicsArt", "high", 30, "Mobile photo manipulation app detected."),
    ("gimp", "GIMP", "critical", 38, "Open-source raster editor capable of pixel-level tampering."),
    ("lightroom", "Adobe Lightroom", "medium", 18, "Post-processing tool detected; verify original camera file."),
    ("pixelmator", "Pixelmator", "high", 30, "Raster editing application detected."),
    ("affinity", "Affinity Photo", "high", 30, "Raster editing application detected."),
    ("photopea", "Photopea", "critical", 40, "Browser-based Photoshop clone detected."),
    ("whatsapp", "WhatsApp Compression", "medium", 16, "Re-encoded by WhatsApp; original EXIF metadata and camera integrity tags are typically stripped."),
    ("telegram", "Telegram Compression", "medium", 14, "Re-encoded by Telegram messaging pipeline."),
]

STANDARD_ASPECT_RATIOS = [
    ("9:16 (Mobile Screenshot)", 9 / 16),
    ("9:19.5 (Modern Phone)", 9 / 19.5),
    ("9:20 (Tall Phone)", 9 / 20),
    ("3:4 (Portrait Photo)", 3 / 4),
    ("4:3 (Standard Photo)", 4 / 3),
    ("16:9 (Widescreen)", 16 / 9),
    ("1:1 (Square)", 1.0),
]

ASCII_TEXT_PATTERN = re.compile(rb"[A-Za-z0-9._/\- :()]{4,80}")


def _detect_image_format(data: bytes) -> str:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        return "WEBP"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "GIF"
    return "UNKNOWN"


def _parse_png_dimensions(data: bytes) -> tuple[int | None, int | None]:
    if len(data) >= 24 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        return int(width), int(height)
    return None, None


def _parse_jpeg_dimensions(data: bytes) -> tuple[int | None, int | None]:
    idx = 2
    length = len(data)
    while idx < length - 9:
        if data[idx] != 0xFF:
            idx += 1
            continue
        marker = data[idx + 1]
        if marker in {0xC0, 0xC1, 0xC2}:
            height, width = struct.unpack(">HH", data[idx + 5 : idx + 9])
            return int(width), int(height)
        if marker in {0xD8, 0xD9} or 0xD0 <= marker <= 0xD7:
            idx += 2
            continue
        if idx + 4 > length:
            break
        seg_len = struct.unpack(">H", data[idx + 2 : idx + 4])[0]
        if seg_len < 2:
            break
        idx += 2 + seg_len
    return None, None


def _parse_gif_dimensions(data: bytes) -> tuple[int | None, int | None]:
    if len(data) >= 10:
        width, height = struct.unpack("<HH", data[6:10])
        return int(width), int(height)
    return None, None


def _extract_dimensions(data: bytes, fmt: str) -> tuple[int | None, int | None]:
    if fmt == "PNG":
        return _parse_png_dimensions(data)
    if fmt == "JPEG":
        return _parse_jpeg_dimensions(data)
    if fmt == "GIF":
        return _parse_gif_dimensions(data)
    return None, None


def _check_aspect_ratio(width: int | None, height: int | None) -> dict:
    if not width or not height:
        return {
            "width": width,
            "height": height,
            "ratio": None,
            "closest_standard": "Unknown",
            "deviation_pct": None,
            "is_unusual_crop": False,
        }

    ratio = width / height
    closest_label, closest_val = min(
        STANDARD_ASPECT_RATIOS, key=lambda item: abs(item[1] - ratio)
    )
    deviation_pct = round((abs(ratio - closest_val) / closest_val) * 100, 1)
    return {
        "width": width,
        "height": height,
        "ratio": round(ratio, 3),
        "closest_standard": closest_label,
        "deviation_pct": deviation_pct,
        "is_unusual_crop": deviation_pct > 18.0,
    }


def _extract_exif_marker_presence(data: bytes, fmt: str) -> dict:
    has_exif = b"Exif\x00\x00" in data
    has_xmp = b"http://ns.adobe.com/xap" in data or b"<x:xmpmeta" in data
    has_icc = b"ICC_PROFILE" in data
    has_png_text = fmt == "PNG" and (b"tEXt" in data or b"iTXt" in data or b"zTXt" in data)
    return {
        "has_exif_segment": has_exif,
        "has_xmp_metadata": has_xmp,
        "has_icc_profile": has_icc,
        "has_png_text_chunks": has_png_text,
    }


def inspect_evidence_bytes(
    file_bytes: bytes,
    filename: str = "evidence.png",
    claimed_source: str = "payment_screenshot",
) -> dict:
    if not file_bytes:
        raise ValueError("Uploaded evidence file is empty.")

    sha256_hash = hashlib.sha256(file_bytes).hexdigest()
    md5_hash = hashlib.md5(file_bytes).hexdigest()
    fmt = _detect_image_format(file_bytes)
    width, height = _extract_dimensions(file_bytes, fmt)
    aspect = _check_aspect_ratio(width, height)
    markers = _extract_exif_marker_presence(file_bytes, fmt)

    scan_window = file_bytes[: min(len(file_bytes), 512 * 1024)].decode("latin-1", errors="ignore")
    lower_scan = f"{filename} {scan_window}".lower()

    matched_software = []
    risk_score = 0
    flags = []

    for token, label, severity, weight, detail in EDITOR_SIGNATURES:
        if token in lower_scan:
            matched_software.append(label)
            risk_score += weight
            flags.append(
                {
                    "code": f"SOFTWARE_{token.upper()}",
                    "severity": severity,
                    "title": f"Software / Re-encoding Signature: {label}",
                    "detail": detail,
                }
            )

    if markers["has_xmp_metadata"]:
        risk_score += 20
        flags.append(
            {
                "code": "XMP_METADATA_PRESENT",
                "severity": "medium",
                "title": "XMP Editing Packet Detected",
                "detail": "Embedded XMP XML metadata is commonly written by desktop or mobile editing tools.",
            }
        )

    if aspect["is_unusual_crop"]:
        risk_score += 20
        flags.append(
            {
                "code": "MISMATCHED_ASPECT_RATIO",
                "severity": "medium",
                "title": f"Unusual Cropped Aspect Ratio ({aspect['deviation_pct']}% off {aspect['closest_standard']})",
                "detail": f"Dimensions {width}x{height} deviate significantly from standard phone/screenshot aspect ratios.",
            }
        )

    if claimed_source == "original_camera_photo" and not markers["has_exif_segment"]:
        risk_score += 22
        flags.append(
            {
                "code": "STRIPPED_CAMERA_EXIF",
                "severity": "high",
                "title": "Missing EXIF Segment on Claimed Original Photo",
                "detail": "Genuine camera originals typically contain an Exif header. Stripping indicates forwarding or re-saving.",
            }
        )

    sample_strings = [
        m.decode("ascii", errors="ignore").strip()
        for m in ASCII_TEXT_PATTERN.findall(file_bytes[:65536])
    ]
    interesting_strings = [
        s
        for s in sample_strings
        if any(k in s.lower() for k in ("photoshop", "canva", "adobe", "snapseed", "gimp", "whatsapp", "exif", "software", "creator"))
    ][:12]

    clamped_score = min(100, risk_score)
    if clamped_score >= 60:
        verdict = "high_tampering_risk"
        recommendation = "Suspect manipulation or heavy re-encoding. Request the unedited original file and verify payment UTR directly with the bank."
    elif clamped_score >= 25:
        verdict = "compressed_or_edited"
        recommendation = "Image shows compression or partial editing markers. Treat as secondary evidence and corroborate with bank statements."
    else:
        verdict = "no_obvious_edit_signatures"
        recommendation = "No known editor signatures or severe crop anomalies detected. Preserve the SHA-256 hash for chain-of-custody."

    return {
        "filename": filename,
        "format": fmt,
        "size_bytes": len(file_bytes),
        "hashes": {
            "sha256": sha256_hash,
            "md5": md5_hash,
        },
        "dimensions": aspect,
        "metadata_markers": markers,
        "matched_software": sorted(set(matched_software)),
        "extracted_clues": interesting_strings,
        "tampering_score": clamped_score,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
    }