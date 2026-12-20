from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.services.warrant_forensics import verify_warrant_document

router = APIRouter(prefix="/api/documents", tags=["Warrant & Notice Forensics"])


class TextNoticeVerifyRequest(BaseModel):
    filename: str = Field(default="pasted_notice.txt", max_length=120)
    text: str = Field(..., min_length=10, max_length=12000)


@router.post("/verify")
async def verify_uploaded_notice(
    file: UploadFile | None = File(default=None),
    extracted_text: str | None = Form(default=None),
):
    raw_bytes = await file.read() if file is not None else None
    fname = file.filename if file is not None and file.filename else "notice_upload"

    try:
        return verify_warrant_document(
            file_bytes=raw_bytes,
            filename=fname,
            extracted_text=extracted_text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/verify-text")
def verify_notice_text_only(body: TextNoticeVerifyRequest):
    try:
        return verify_warrant_document(
            file_bytes=None,
            filename=body.filename,
            extracted_text=body.text,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc