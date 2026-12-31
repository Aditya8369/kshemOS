"""Multimedia Manipulation & Context Verification Engine service."""

from __future__ import annotations

import hashlib
import io
import math
import os
import struct
import wave
from copy import deepcopy
from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import uuid4

from app.services.custody_ledger import vault_ledger

MAX_MEDIA_BYTES = int(os.getenv("MULTIMEDIA_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))

SUPPORTED_MEDIA: dict[str, tuple[str, str]] = {
    ".jpg": ("image", "image/jpeg"),
    ".jpeg": ("image", "image/jpeg"),
    ".png": ("image", "image/png"),
    ".webp": ("image", "image/webp"),
    ".mp4": ("video", "video/mp4"),
    ".mov": ("video", "video/quicktime"),
    ".webm": ("video", "video/webm"),
    ".mp3": ("audio", "audio/mpeg"),
    ".wav": ("audio", "audio/wav"),
    ".m4a": ("audio", "audio/mp4"),
}

EDITING_SOFTWARE_TOKENS = ("photoshop", "gimp", "canva", "pixlr", "lightroom", "snapseed", "premiere", "after effects", "audacity")

_LOCK = Lock()
_RECORDS: dict[str, dict[str, Any]] = {}
_MALWARE_SCANNER = None



def set_malware_scanner(scanner) -> None:
    """Configure a scanner callable: scanner(filename, bytes, sha256) -> bool."""
    global _MALWARE_SCANNER
    _MALWARE_SCANNER = scanner


def reset_multimedia_store() -> None:
    with _LOCK:
        _RECORDS.clear()\n    global _MALWARE_SCANNER\n    _MALWARE_SCANNER = None


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_media_signature(filename: str, raw_bytes: bytes) -> tuple[str, str, str]:
    """Validate extension, size, and actual magic-byte file signature."""
    if not filename:
        raise ValueError("Uploaded file must have a filename.")
    safe_name = os.path.basename(filename).strip()
    ext = os.path.splitext(safe_name.lower())[1]
    if ext not in SUPPORTED_MEDIA:
        raise ValueError(f"Unsupported media format '{ext}'. Allowed: {', '.join(sorted(SUPPORTED_MEDIA))}.")
    if not raw_bytes:
        raise ValueError("Uploaded media file is empty.")
    if len(raw_bytes) > MAX_MEDIA_BYTES:
        raise ValueError(f"Uploaded media file exceeds the {MAX_MEDIA_BYTES // (1024 * 1024)} MB limit.")

    media_type, mime_type = SUPPORTED_MEDIA[ext]

    if ext in {".jpg", ".jpeg"} and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("Invalid JPEG file signature.")
    if ext == ".png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG file signature.")
    if ext == ".webp" and not (len(raw_bytes) >= 12 and raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WEBP"):
        raise ValueError("Invalid WebP file signature.")
    if ext == ".wav" and not (len(raw_bytes) >= 12 and raw_bytes.startswith(b"RIFF") and raw_bytes[8:12] == b"WAVE"):
        raise ValueError("Invalid WAV file signature.")
    if ext == ".webm" and not raw_bytes.startswith(b"\x1a\x45\xdf\xa3"):
        raise ValueError("Invalid WebM file signature.")
    if ext in {".mp4", ".mov", ".m4a"} and not (len(raw_bytes) >= 12 and b"ftyp" in raw_bytes[4:12]):
        raise ValueError(f"Invalid {ext.upper().lstrip('.')} container signature.")
    if ext == ".mp3" and not (raw_bytes.startswith(b"ID3") or (len(raw_bytes) >= 2 and raw_bytes[0] == 0xFF and (raw_bytes[1] & 0xE0) == 0xE0)):
        raise ValueError("Invalid MP3 file signature.")

    return safe_name, media_type, mime_type


def _extract_metadata(media_type: str, ext: str, raw_bytes: bytes) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "media_type": media_type,
        "format": ext.lstrip("."),
        "size_bytes": len(raw_bytes),
        "available": False,
        "camera_make": None,
        "camera_model": None,
        "software": None,
        "datetime_original": None,
        "gps": None,
        "dimensions": None,
        "duration_seconds": None,
        "sample_rate": None,
        "channels": None,
        "note": None,
    }

    if media_type == "image":
        try:
            from PIL import ExifTags, Image

            with Image.open(io.BytesIO(raw_bytes)) as img:
                meta["dimensions"] = {"width": img.width, "height": img.height}
                exif = img.getexif()
                if exif:
                    meta["available"] = True
                    tag_map = {ExifTags.TAGS.get(k, str(k)): v for k, v in exif.items()}
                    meta["camera_make"] = str(tag_map.get("Make")).strip() if tag_map.get("Make") else None
                    meta["camera_model"] = str(tag_map.get("Model")).strip() if tag_map.get("Model") else None
                    meta["software"] = str(tag_map.get("Software")).strip() if tag_map.get("Software") else None
                    meta["datetime_original"] = str(tag_map.get("DateTimeOriginal") or tag_map.get("DateTime")).strip() if (tag_map.get("DateTimeOriginal") or tag_map.get("DateTime")) else None
                else:
                    meta["note"] = "No EXIF metadata embedded in image (unavailable, not suspicious by default)."
        except Exception:
            meta["note"] = "Image metadata extraction unavailable for this file."
        return meta

    if media_type == "audio" and ext == ".wav":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                meta["channels"] = wf.getnchannels()
                meta["sample_rate"] = rate
                meta["duration_seconds"] = round(frames / float(rate), 3) if rate > 0 else None
                meta["available"] = True
        except Exception:
            meta["note"] = "WAV header inspection unavailable."
        return meta

    meta["note"] = (
        f"Deep stream/frame metadata extraction for .{ext.lstrip('.')} requires ffmpeg/ffprobe, "
        "which is not configured in this runtime."
    )
    return meta


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _analyze_media(media_type: str, ext: str, raw_bytes: bytes, metadata: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    software = (metadata.get("software") or "").lower()
    if software and any(tok in software for tok in EDITING_SOFTWARE_TOKENS):
        findings.append(
            {
                "id": "editing_software_metadata",
                "category": "metadata_inconsistency",
                "severity": "medium",
                "confidence": 0.7,
                "description": f"Embedded Software metadata indicates editing tool: '{metadata.get('software')}'.",
                "method": "exif_metadata_inspection",
                "recommendation": "Ordinary editing or resizing is common; corroborate with original source and context.",
            }
        )

    if media_type == "audio" and ext == ".wav":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                if wf.getsampwidth() == 2 and wf.getnframes() > 0:
                    sample_count = min(wf.getnframes(), 48000)
                    raw_frames = wf.readframes(sample_count)
                    samples = struct.unpack(f"<{sample_count * wf.getnchannels()}h", raw_frames[: sample_count * wf.getnchannels() * 2])
                    jumps = sum(
                        1
                        for i in range(1, len(samples))
                        if abs(samples[i] - samples[i - 1]) > 28000
                    )
                    if jumps >= 5:
                        findings.append(
                            {
                                "id": "wav_amplitude_discontinuity",
                                "category": "audio_discontinuity",
                                "severity": "medium",
                                "confidence": 0.55,
                                "description": f"Detected {jumps} abrupt amplitude jump(s) in WAV waveform sample.",
                                "method": "waveform_delta_inspection",
                                "recommendation": "Inspect timestamped waveform segments for splicing or clipping.",
                            }
                        )
        except Exception:
            pass

    return findings


def _verify_context(
    metadata: dict[str, Any],
    context: dict[str, Any] | None,
) -> dict[str, Any]:
    if not context:
        return {"status": "inconclusive", "checks": [], "note": "No incident context supplied for comparison."}

    checks: list[dict[str, Any]] = []
    reported_ts = context.get("incident_timestamp")
    media_ts = metadata.get("datetime_original")
    if reported_ts and media_ts:
        if reported_ts[:10] != media_ts.replace(":", "-")[:10]:
            checks.append(
                {
                    "field": "timestamp",
                    "status": "inconsistent",
                    "reported": reported_ts,
                    "observed": media_ts,
                    "explanation": "Embedded media date does not match reported incident date (account for timezone differences).",
                }
            )
        else:
            checks.append(
                {
                    "field": "timestamp",
                    "status": "consistent",
                    "reported": reported_ts,
                    "observed": media_ts,
                    "explanation": "Embedded media date aligns with reported incident date.",
                }
            )
    else:
        checks.append(
            {
                "field": "timestamp",
                "status": "unavailable",
                "explanation": "Insufficient timestamp metadata to compare against incident timeline.",
            }
        )

    rep_gps = context.get("gps")
    med_gps = metadata.get("gps")
    tol_km = float(context.get("distance_tolerance_km", 10.0))
    if isinstance(rep_gps, dict) and isinstance(med_gps, dict):
        dist = _haversine_km(rep_gps["lat"], rep_gps["lon"], med_gps["lat"], med_gps["lon"])
        if dist > tol_km:
            checks.append(
                {
                    "field": "gps",
                    "status": "inconsistent",
                    "distance_km": round(dist, 2),
                    "explanation": f"Media GPS differs from claimed location by {dist:.1f} km (tolerance: {tol_km} km).",
                }
            )
        else:
            checks.append(
                {
                    "field": "gps",
                    "status": "consistent",
                    "distance_km": round(dist, 2),
                    "explanation": "Media GPS is within configured tolerance of claimed location.",
                }
            )

    inconsistent = any(c["status"] == "inconsistent" for c in checks)
    return {
        "status": "inconsistent" if inconsistent else "inconclusive",
        "checks": checks,
    }


def upload_media_evidence(
    user_subject: str,
    *,
    filename: str,
    raw_bytes: bytes,
    incident_id: str | None = None,
) -> dict[str, Any]:
    safe_name, media_type, mime_type = validate_media_signature(filename, raw_bytes)
    ext = os.path.splitext(safe_name.lower())[1]
    sha256_hash = hashlib.sha256(raw_bytes).hexdigest()
    vault_res = vault_ledger.intake_artifact(filename=safe_name, content=raw_bytes, actor=user_subject)

    evidence_id = f"mmed-{uuid4().hex[:12]}"
    now = _now_iso()
    record = {
        "evidence_id": evidence_id,
        "user_subject": user_subject,
        "incident_id": incident_id,
        "filename": safe_name,
        "ext": ext,
        "media_type": media_type,
        "mime_type": mime_type,
        "size_bytes": len(raw_bytes),
        "sha256": sha256_hash,
        "vault_artifact_id": vault_res["artifact_id"],
        "status": "queued",
        "quarantine_status": "pending",
        "scan_status": "pending",
        "validation_passed": True,
        "quarantine_history": [
            {
                "from": None,
                "to": "pending",
                "actor": user_subject,
                "timestamp": now,
                "reason": "File uploaded into quarantine.",
            }
        ],
        "metadata": None,
        "findings": [],
        "context_verification": None,
        "risk_assessment": None,
        "raw_bytes": raw_bytes,
        "uploaded_at": now,
        "analyzed_at": None,
    }
    with _LOCK:
        _RECORDS[evidence_id] = record
    return _public_view(record)


def _public_view(rec: dict[str, Any]) -> dict[str, Any]:
    copy = {k: deepcopy(v) for k, v in rec.items() if k not in {"user_subject", "raw_bytes", "ext"}}
    return copy


def run_multimedia_analysis(
    evidence_id: str,
    user_subject: str,
    *,
    context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        if rec.get("quarantine_status") != "approved":
            raise ValueError("Evidence must be approved before analysis.")
        rec["status"] = "processing"
        raw_bytes = rec["raw_bytes"]
        media_type = rec["media_type"]
        ext = rec["ext"]

    metadata = _extract_metadata(media_type, ext, raw_bytes)
    findings = _analyze_media(media_type, ext, raw_bytes, metadata)
    ctx_ver = _verify_context(metadata, context)

    # Deterministic scoring: never penalize missing metadata
    score = 0
    for f in findings:
        score += 25 if f["severity"] == "medium" else 40 if f["severity"] == "high" else 10
    if ctx_ver["status"] == "inconsistent":
        score += 30
    score = min(100, score)
    level = "Critical" if score >= 75 else "High" if score >= 50 else "Medium" if score >= 25 else "Low"

    risk_assessment = {
        "risk_score": score,
        "risk_level": level,
        "disclaimer": (
            "Automated findings are investigative indicators and do not replace expert forensic examination. "
            "Missing metadata is not penalized as manipulation."
        ),
    }

    with _LOCK:
        rec["metadata"] = metadata
        rec["findings"] = findings
        rec["context_verification"] = ctx_ver
        rec["risk_assessment"] = risk_assessment
        rec["status"] = "completed"
        rec["analyzed_at"] = _now_iso()
        return _public_view(rec)


def get_media_record(evidence_id: str, user_subject: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        return _public_view(rec)


def list_media_history(user_subject: str) -> list[dict[str, Any]]:
    with _LOCK:
        items = [_public_view(r) for r in _RECORDS.values() if r["user_subject"] == user_subject]
    items.sort(key=lambda r: r["uploaded_at"], reverse=True)
    return items


def delete_media_record(evidence_id: str, user_subject: str) -> bool:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec or rec["user_subject"] != user_subject:
            return False
        _RECORDS.pop(evidence_id, None)
        return True


def _record_quarantine_transition(
    rec: dict[str, Any], new_status: str, actor: str, reason: str
) -> None:
    old_status = rec["quarantine_status"]
    vault_ledger.transfer_custody(
        rec["vault_artifact_id"],
        actor=actor,
        recipient=new_status,
        action=f"QUARANTINE_{new_status.upper()}",
    )
    rec["quarantine_status"] = new_status
    rec["quarantine_history"].append({
        "from": old_status,
        "to": new_status,
        "actor": actor,
        "timestamp": _now_iso(),
        "reason": reason,
    })


def scan_quarantined_media(evidence_id: str, user_subject: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        if rec["quarantine_status"] != "pending":
            raise ValueError("Only pending quarantined files can be scanned.")
        scanner = _MALWARE_SCANNER
        if scanner is None:
            rec["scan_status"] = "failed"
            rec["quarantine_history"].append({
                "from": "pending",
                "to": "scan_failed",
                "actor": user_subject,
                "timestamp": _now_iso(),
                "reason": "No malware scanner is configured.",
            })
            return _public_view(rec)
        filename = rec["filename"]
        raw_bytes = rec["raw_bytes"]
        digest = rec["sha256"]

    try:
        clean = scanner(filename, raw_bytes, digest)
        if clean is not True:
            raise ValueError("Malware scanner did not return a clean result.")
    except Exception:
        with _LOCK:
            rec = _RECORDS.get(evidence_id)
            if rec:
                rec["scan_status"] = "failed"
                rec["quarantine_history"].append({
                    "from": "pending",
                    "to": "scan_failed",
                    "actor": user_subject,
                    "timestamp": _now_iso(),
                    "reason": "Malware scan failed or detected a threat.",
                })
                return _public_view(rec)
        return None

    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec:
            return None
        rec["scan_status"] = "clean"
        rec["quarantine_history"].append({
            "from": "pending",
            "to": "scan_clean",
            "actor": user_subject,
            "timestamp": _now_iso(),
            "reason": "Malware scan completed successfully.",
        })
        return _public_view(rec)


def approve_quarantined_media(evidence_id: str, actor: str) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec:
            return None
        if rec["quarantine_status"] != "pending":
            raise ValueError("Evidence is not pending approval.")
        if rec["scan_status"] != "clean" or not rec["validation_passed"]:
            raise ValueError("Evidence cannot be released without successful validation and a clean scan.")
        _record_quarantine_transition(rec, "approved", actor, "Approved after clean malware scan.")
        return _public_view(rec)


def reject_quarantined_media(
    evidence_id: str, actor: str, reason: str = "Rejected by reviewer."
) -> dict[str, Any] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec:
            return None
        if rec["quarantine_status"] != "pending":
            raise ValueError("Only pending evidence can be rejected.")
        _record_quarantine_transition(rec, "rejected", actor, reason)
        return _public_view(rec)


def get_released_media_content(
    evidence_id: str, user_subject: str
) -> tuple[bytes, str, str] | None:
    with _LOCK:
        rec = _RECORDS.get(evidence_id)
        if not rec or rec["user_subject"] != user_subject:
            return None
        if rec["quarantine_status"] != "approved":
            raise PermissionError("Quarantined evidence is not available for download.")
        return rec["raw_bytes"], rec["mime_type"], rec["filename"]
