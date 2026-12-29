"""API router for streaming chunked evidence uploads with checksum, magic-byte validation, and vault commit."""

from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.services.chunked_evidence_upload import (
    ChecksumMismatchError,
    ChunkedUploadError,
    MagicByteValidationError,
    QuotaExceededError,
    chunked_uploader,
)

router = APIRouter(prefix="/api/evidence/uploads", tags=["chunked-evidence-uploads"])


class InitUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    total_chunks: int = Field(..., ge=1)
    expected_sha256: str = Field(..., min_length=64, max_length=64)
    max_bytes: Optional[int] = None
    case_id: str = Field(default="CASE-CHUNKED-UPLOAD", min_length=1)
    incident_id: Optional[str] = None
    category: str = Field(default="other")
    title: Optional[str] = None
    ingested_by: str = Field(default="OFF-VAULT-UPLOAD")
    officer_name: str = Field(default="Evidence Officer")
    mime_type: str = Field(default="application/octet-stream")
    ttl_seconds: Optional[int] = Field(default=None, ge=1)


@router.post("/init")
def init_chunked_upload(payload: InitUploadRequest) -> dict:
    """Initialize a resumable disk-backed chunked evidence upload session."""
    try:
        return chunked_uploader.init_upload(**payload.model_dump())
    except QuotaExceededError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{upload_id}/chunk/{index}")
async def upload_evidence_chunk(
    upload_id: str,
    index: int,
    request: Request,
    x_chunk_sha256: str = Header(...),
) -> dict:
    """Upload a single chunk with per-chunk SHA-256 verification and quota enforcement."""
    data = await request.body()
    try:
        return chunked_uploader.upload_chunk(
            upload_id=upload_id,
            index=index,
            data=data,
            chunk_sha256=x_chunk_sha256,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except QuotaExceededError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ChecksumMismatchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{upload_id}/status")
@router.get("/{upload_id}/missing")
def get_upload_status(upload_id: str) -> dict:
    """Query uploaded/missing chunk indices and byte quota status to resume an interrupted upload."""
    try:
        return chunked_uploader.get_resume_status(upload_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{upload_id}/finalize")
def finalize_chunked_upload(upload_id: str) -> dict:
    """Verify staged chunks, check magic bytes, and atomically commit artifact to Evidence Vault."""
    try:
        return chunked_uploader.finalize(upload_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ChecksumMismatchError, MagicByteValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/cleanup")
def cleanup_expired_uploads() -> dict:
    """Purge expired uncommitted chunk upload sessions."""
    removed = chunked_uploader.expire_stale_sessions()
    return {"expired_sessions_removed": removed}
