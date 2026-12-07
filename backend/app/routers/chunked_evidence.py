"""API router for streaming chunked evidence uploads with checksum & magic-byte validation."""

from fastapi import APIRouter, HTTPException, Request, Header
from pydantic import BaseModel, Field

from app.services.chunked_evidence_upload import (
    ChecksumMismatchError,
    ChunkedUploadError,
    MagicByteValidationError,
    chunked_uploader,
)

router = APIRouter(prefix="/api/evidence/uploads", tags=["chunked-evidence-uploads"])


class InitUploadRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    total_chunks: int = Field(..., ge=1)
    expected_sha256: str = Field(..., min_length=64, max_length=64)
    max_bytes: int | None = None


@router.post("/init")
def init_chunked_upload(payload: InitUploadRequest) -> dict:
    """Initialize a resumable chunked evidence upload session."""
    try:
        return chunked_uploader.init_upload(**payload.model_dump())
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{upload_id}/chunk/{index}")
async def upload_evidence_chunk(
    upload_id: str,
    index: int,
    request: Request,
    x_chunk_sha256: str = Header(...),
) -> dict:
    """Upload a single chunk with per-chunk SHA-256 verification."""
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
    except ChecksumMismatchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{upload_id}/status")
def get_upload_status(upload_id: str) -> dict:
    """Query missing chunk indices to resume an interrupted upload."""
    try:
        return {"upload_id": upload_id, "missing_chunks": chunked_uploader.missing_chunks(upload_id)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{upload_id}/finalize")
def finalize_chunked_upload(upload_id: str) -> dict:
    """Assemble chunks, verify composite SHA-256, and enforce magic-byte MIME gate."""
    try:
        return chunked_uploader.finalize(upload_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ChecksumMismatchError, MagicByteValidationError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ChunkedUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
