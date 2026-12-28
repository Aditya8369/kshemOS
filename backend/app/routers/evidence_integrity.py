from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app.services.media_metadata import inspect_evidence_bytes

router = APIRouter(prefix="/api/evidence-integrity", tags=["Evidence Screenshot Integrity"])

MAX_EVIDENCE_BYTES = 15 * 1024 * 1024


@router.post("/inspect")
async def inspect_evidence_file(
    file: UploadFile = File(...),
    claimed_source: str = Form(default="payment_screenshot"),
):
    raw = await file.read()
    if len(raw) > MAX_EVIDENCE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Evidence image exceeds maximum allowed size of 15 MB.",
        )
    try:
        return inspect_evidence_bytes(
            file_bytes=raw,
            filename=file.filename or "evidence.png",
            claimed_source=claimed_source,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc