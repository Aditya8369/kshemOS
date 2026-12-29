"""API router for Section 63 BSA Merkle-tree evidence manifest & detached signature verification."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.security import Principal, get_current_principal
from app.services.merkle_affidavit import (
    AffidavitValidationError,
    compile_signed_manifest,
    validate_and_compile_manifest,
    verify_merkle_proof,
    verify_signed_manifest,
)

router = APIRouter(prefix="/api/merkle-affidavit", tags=["merkle-affidavit"])


class CompileManifestRequest(BaseModel):
    case_id: str = Field(..., min_length=1)
    officer_badge_id: str = Field(..., min_length=1)
    artifact_digests: list[str] = Field(..., min_length=1)


class ValidatedCompileRequest(BaseModel):
    case_id: str = Field(..., min_length=1)
    officer_badge_id: str = Field(default="")
    artifacts: list[dict] = Field(default_factory=list)
    expected_ledger_hashes: dict[str, str] | None = None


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


@router.post("/compile-validated")
def compile_validated_bsa_manifest(
    payload: ValidatedCompileRequest,
    principal: Principal = Depends(get_current_principal),
) -> JSONResponse:
    """Validate BSA Section 63 metadata completeness & custody ledger hashes before compiling."""
    badge = principal.officer_id or principal.subject or payload.officer_badge_id
    try:
        result = validate_and_compile_manifest(
            case_id=payload.case_id,
            officer_badge_id=badge,
            artifacts=payload.artifacts,
            ledger_hashes=payload.expected_ledger_hashes,
        )
        return JSONResponse(status_code=200, content=result)
    except AffidavitValidationError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "code": "affidavit_validation_failed",
                "detail": str(exc),
                "errors": exc.errors,
            },
        )
