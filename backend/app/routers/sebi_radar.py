from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.sebi_impersonation_radar import (
    SEBI_REPORTING_LINKS,
    inspect_sebi_impersonation,
)

router = APIRouter(prefix="/api/sebi-radar", tags=["SEBI Impersonation Radar"])


class SebiInspectRequest(BaseModel):
    group_name: str = Field(default="", max_length=140)
    claimed_entity: str = Field(default="", max_length=140)
    sebi_reg_id: str = Field(default="", max_length=40)
    app_or_site_url: str = Field(default="", max_length=500)
    chat_or_cert_text: str = Field(default="", max_length=6000)
    promised_monthly_return_pct: float = Field(default=0.0, ge=0.0, le=1000.0)


@router.get("/links")
def get_sebi_reporting_links():
    return SEBI_REPORTING_LINKS


@router.post("/inspect")
def inspect_sebi_impersonation_endpoint(body: SebiInspectRequest):
    try:
        return inspect_sebi_impersonation(
            group_name=body.group_name,
            claimed_entity=body.claimed_entity,
            sebi_reg_id=body.sebi_reg_id,
            app_or_site_url=body.app_or_site_url,
            chat_or_cert_text=body.chat_or_cert_text,
            promised_monthly_return_pct=body.promised_monthly_return_pct,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc