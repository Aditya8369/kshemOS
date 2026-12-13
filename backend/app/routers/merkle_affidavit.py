"""API router for Section 63 BSA Merkle-tree evidence manifest & detached signature verification."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.merkle_affidavit import (
    compile_signed_manifest,
    verify_merkle_proof,
    verify_signed_manifest,
)

router = APIRouter(prefix="/api/merkle-affidavit", tags=["merkle-affidavit"])


class CompileManifestRequest(BaseModel):
    case_id: str = Field(..., min_length=1)
    officer_badge_id: str = Field(..., min_length=1)
    artifact_digests: list[str] = Field(..., min_length=1)


class VerifyManifestRequest(BaseModel):
    manifest: dict
    detached_signature: str
    leaf_digest: str | None = None
    proof: list[dict] | None = None


@router.post("/compile")
def compile_bsa_manifest(
    payload: CompileManifestRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Compile a Merkle-tree manifest and detached HMAC signature."""
    badge = principal.officer_id or principal.subject or payload.officer_badge_id
    try:
        return compile_signed_manifest(
            case_id=payload.case_id,
            officer_badge_id=badge,
            artifact_digests=payload.artifact_digests,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/verify")
def verify_bsa_manifest(
    payload: VerifyManifestRequest,
    principal: Principal = Depends(get_current_principal),
) -> dict:
    """Verify detached manifest signature and optional artifact Merkle inclusion proof."""
    sig_ok = verify_signed_manifest(
        manifest=payload.manifest,
        detached_signature=payload.detached_signature,
    )
    proof_ok = None
    if payload.leaf_digest is not None and payload.proof is not None:
        proof_ok = verify_merkle_proof(
            payload.leaf_digest,
            payload.proof,
            payload.manifest.get("merkle_root", ""),
        )
    return {
        "signature_valid": sig_ok,
        "proof_valid": proof_ok,
        "valid": sig_ok and (proof_ok is not False),
    }
