from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.upi_parser import inspect_upi_uri

router = APIRouter(prefix="/api/upi", tags=["UPI Payload & QR Inspector"])


class UpiInspectRequest(BaseModel):
    payload: str = Field(..., min_length=3, max_length=2048)


@router.post("/inspect")
def inspect_upi_payload(body: UpiInspectRequest):
    try:
        return inspect_upi_uri(body.payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc