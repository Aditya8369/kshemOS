from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.header_parser import analyze_email_headers

router = APIRouter(prefix="/api/email-forensics", tags=["Email Header Forensics"])


class EmailHeaderRequest(BaseModel):
    raw_headers: str = Field(..., min_length=10, max_length=25000)


@router.post("/analyze")
def analyze_email_headers_endpoint(body: EmailHeaderRequest):
    try:
        return analyze_email_headers(body.raw_headers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc