from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.services.currency_scan import analyze_currency_image
from app.services.serial_auditor import (
    KNOWN_COUNTERFEIT_SERIES,
    audit_currency_batch,
)

router = APIRouter(prefix="/api/currency-batch", tags=["Currency Serial Batch Auditor"])


class CurrencyNoteEntry(BaseModel):
    serial_number: str = Field(..., min_length=1, max_length=24)
    denomination: int = Field(default=500, gt=0)


class BatchAuditRequest(BaseModel):
    officer_name: str = Field(
        default="Duty Officer — Cash Forensics Desk", max_length=120
    )
    location: str = Field(
        default="Pune Cyber & Economic Offences Unit", max_length=120
    )
    notes: list[CurrencyNoteEntry] = Field(..., min_length=1, max_length=500)


@router.get("/watch-ranges")
def list_counterfeit_serial_ranges():
    return {
        "count": len(KNOWN_COUNTERFEIT_SERIES),
        "ranges": KNOWN_COUNTERFEIT_SERIES,
    }


@router.post("/audit")
def audit_currency_batch_endpoint(body: BatchAuditRequest):
    try:
        return audit_currency_batch(
            notes=[n.model_dump() for n in body.notes],
            officer_name=body.officer_name,
            location=body.location,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


_MAX_BATCH_FILES = 100
_MAX_FILE_BYTES = 10 * 1024 * 1024


def scan_currency_batch(
    uploads: list[tuple[str, bytes]],
    scanner_fn: Callable[[bytes], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Deduplicate uploaded currency images by SHA-256 and build a forensic manifest."""
    active_scanner = scanner_fn or analyze_currency_image
    seen_hashes: dict[str, int] = {}
    unique_results: dict[str, dict[str, Any]] = {}
    items: list[dict[str, Any]] = []

    unique_images = 0
    duplicate_images = 0
    scanner_invocations = 0
    scanned_images = 0
    failed_images = 0
    rejected_images = 0

    for idx, (filename, image_bytes) in enumerate(uploads):
        now_iso = datetime.now(timezone.utc).isoformat()
        if not image_bytes:
            rejected_images += 1
            items.append(
                {
                    "index": idx,
                    "filename": filename,
                    "sha256": hashlib.sha256(b"").hexdigest(),
                    "duplicate": False,
                    "duplicate_of": None,
                    "verdict": None,
                    "status": "rejected",
                    "error": "Empty image upload",
                    "scan_result": None,
                    "processed_at": now_iso,
                }
            )
            continue

        digest = hashlib.sha256(image_bytes).hexdigest()
        if digest in seen_hashes:
            duplicate_images += 1
            orig_idx = seen_hashes[digest]
            orig = unique_results[digest]
            status = "duplicate" if orig["error"] is None else "failed"
            if orig["error"] is not None:
                failed_images += 1
            items.append(
                {
                    "index": idx,
                    "filename": filename,
                    "sha256": digest,
                    "duplicate": True,
                    "duplicate_of": orig_idx,
                    "verdict": orig["verdict"],
                    "status": status,
                    "error": orig["error"],
                    "scan_result": orig["scan_result"],
                    "processed_at": now_iso,
                }
            )
            continue

        unique_images += 1
        seen_hashes[digest] = idx
        scanner_invocations += 1
        try:
            scan_result = active_scanner(image_bytes)
            verdict = scan_result.get("verdict")
            error = None
            status = "scanned"
            scanned_images += 1
        except Exception as exc:
            scan_result = None
            verdict = None
            error = str(exc)
            status = "failed"
            failed_images += 1

        unique_results[digest] = {
            "verdict": verdict,
            "error": error,
            "scan_result": scan_result,
        }
        items.append(
            {
                "index": idx,
                "filename": filename,
                "sha256": digest,
                "duplicate": False,
                "duplicate_of": None,
                "verdict": verdict,
                "status": status,
                "error": error,
                "scan_result": scan_result,
                "processed_at": now_iso,
            }
        )

    batch_id = "BATCH-" + hashlib.sha256(
        "|".join(item["sha256"] for item in items).encode("utf-8")
    ).hexdigest()[:12]

    manifest = {
        "manifest_version": "1.0",
        "batch_id": batch_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "algorithm": "SHA-256",
        "summary": {
            "total_uploads": len(uploads),
            "unique_images": unique_images,
            "duplicate_images": duplicate_images,
            "scanner_invocations": scanner_invocations,
            "scanned_images": scanned_images,
            "failed_images": failed_images,
            "rejected_images": rejected_images,
        },
        "items": items,
    }
    return {
        "batch_id": batch_id,
        "summary": manifest["summary"],
        "results": items,
        "forensic_manifest": manifest,
    }


@router.post("/scan")
async def scan_currency_batch_endpoint(files: list[UploadFile] = File(...)):
    """Scan a batch of currency note images with SHA-256 deduplication and forensic manifest."""
    if not files or len(files) > _MAX_BATCH_FILES:
        raise HTTPException(
            status_code=400,
            detail=f"Batch must contain between 1 and {_MAX_BATCH_FILES} files",
        )
    uploads: list[tuple[str, bytes]] = []
    for upload in files:
        data = await upload.read(_MAX_FILE_BYTES + 1)
        if len(data) > _MAX_FILE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"File {upload.filename or 'upload'} exceeds maximum size",
            )
        uploads.append((upload.filename or "unnamed", data))
    return scan_currency_batch(uploads)