"""API router for encrypted evidence vault and chain-of-custody verification."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.custody_ledger import vault_ledger

router = APIRouter(prefix="/api/evidence-vault", tags=["evidence-vault"])


class IntakeRequest(BaseModel):
    filename: str = Field(..., min_length=1)
    content_text: str = Field(..., min_length=1)
    actor: str = Field(..., min_length=1)


class TransferRequest(BaseModel):
    actor: str = Field(..., min_length=1)
    recipient: str = Field(..., min_length=1)
    action: str = Field(default="TRANSFER")


@router.post("/intake")
def intake_evidence(
    payload: IntakeRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Hash and register an evidence artifact with an initial custody event."""
    verified_actor = principal.officer_id or principal.subject
    return vault_ledger.intake_artifact(
        filename=payload.filename,
        content=payload.content_text.encode("utf-8"),
        actor=verified_actor,
    )


@router.post("/{artifact_id}/transfer")
def transfer_evidence(
    artifact_id: str,
    payload: TransferRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Append a hash-chained custody transfer event to an artifact."""
    verified_actor = principal.officer_id or principal.subject
    try:
        return vault_ledger.transfer_custody(
            artifact_id=artifact_id,
            actor=verified_actor,
            recipient=payload.recipient,
            action=payload.action,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{artifact_id}/verify")
def verify_evidence_chain(
    artifact_id: str,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Verify the cryptographic integrity of an artifact's custody chain."""
    try:
        return vault_ledger.verify_chain(artifact_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
