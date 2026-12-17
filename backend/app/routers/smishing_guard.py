"""
FastAPI Router for smishing payload inspection.

The analysis implementation lives in app.services.url_forensics
(analyze_smishing_payload); this router is its HTTP surface.
Previously this file duplicated the service code without declaring a
router, so POST /api/smishing/inspect did not exist (issue #388).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.url_forensics import analyze_smishing_payload

router = APIRouter(prefix="/api/smishing", tags=["Smishing Link Inspector"])


class SmishingInspectRequest(BaseModel):
    message_text: str = Field(default="", max_length=4000)
    url: str | None = Field(default=None, max_length=2000)


@router.post("/inspect")
def inspect_smishing_payload(body: SmishingInspectRequest):
    try:
        return analyze_smishing_payload(message_text=body.message_text, url=body.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
