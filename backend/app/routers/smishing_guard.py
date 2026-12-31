"""
FastAPI Router for smishing payload inspection.

The analysis implementation lives in app.services.url_forensics
(analyze_smishing_payload); this router is its HTTP surface.
Previously this file duplicated the service code without declaring a
router, so POST /api/smishing/inspect did not exist (issue #388).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.smishing_url_guard import analyze_smishing_url
from app.services.url_forensics import analyze_smishing_payload

router = APIRouter(prefix="/api/smishing", tags=["Smishing Link Inspector"])


class SafeUrlAnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2000)
    redirect_chain: list[str] = Field(default_factory=list)
    max_redirects: int = Field(default=5, ge=1, le=10)


class SmishingInspectRequest(BaseModel):
    message_text: str = Field(default="", max_length=4000)
    url: str | None = Field(default=None, max_length=2000)


@router.post("/inspect")
def inspect_smishing_payload(body: SmishingInspectRequest):
    try:
        return analyze_smishing_payload(message_text=body.message_text, url=body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyze-url")
def analyze_smishing_url_endpoint(body: SafeUrlAnalyzeRequest):
    """Safely inspect URLs and redirect chains for SSRF targets, homographs, and suspicious TLDs."""
    try:
        return analyze_smishing_url(
            body.url,
            redirect_chain=body.redirect_chain,
            max_redirects=body.max_redirects,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
