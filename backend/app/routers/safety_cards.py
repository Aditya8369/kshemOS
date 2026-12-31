from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.services.card_renderer import (
    OFFICIAL_HELPLINES,
    TOP_5_RED_FLAGS,
    generate_safety_card_bundle,
)

router = APIRouter(prefix="/api/safety-cards", tags=["Printable Safety Card Generator"])


class FamilyContactInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    relation: str = Field(default="Family", max_length=50)
    phone: str = Field(..., min_length=4, max_length=32)


class SafetyCardRequest(BaseModel):
    household_label: str = Field(default="Family Emergency Safety Sheet", max_length=100)
    primary_bank_helpline: str = Field(default="1800-1234 / Official Card Back", max_length=100)
    layout: str = Field(default="poster", max_length=16)
    family_contacts: list[FamilyContactInput] = Field(default_factory=list, max_length=5)


@router.get("/defaults")
def get_safety_card_defaults():
    return {
        "helplines": OFFICIAL_HELPLINES,
        "red_flags": TOP_5_RED_FLAGS,
    }


@router.post("/generate")
def generate_safety_card_endpoint(body: SafetyCardRequest):
    return generate_safety_card_bundle(
        household_label=body.household_label,
        primary_bank_helpline=body.primary_bank_helpline,
        family_contacts=[c.model_dump() for c in body.family_contacts],
        layout=body.layout,
    )


safety_rat_router = APIRouter(prefix="/api/safety", tags=["RAT & Screen-Share Coercion Detector"])


class RatCheckRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=10000)


@safety_rat_router.post("/rat-check")
def check_rat_coercion_endpoint(body: RatCheckRequest):
    """
    Detect RAT APK package names, port signatures, and 9-digit session IDs in
    pasted chat/call transcripts and return uninstall/network-cut instructions.
    """
    from app.services.rat_heuristics import check_rat_signatures
    return check_rat_signatures(body.transcript)