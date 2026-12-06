"""API router for short-lived JWT issuance, verification, JTI revocation, and rate checks."""

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.services.jwt_auth_ratelimit import AuthTokenError, jwt_auth_service, rate_limiter

router = APIRouter(prefix="/api/auth", tags=["auth-security"])


class TokenIssueRequest(BaseModel):
    subject: str = Field(..., min_length=1)
    role: str = Field(..., min_length=1)
    jurisdictions: list[str] = Field(default_factory=list)
    case_ids: list[str] = Field(default_factory=list)


class TokenVerifyRequest(BaseModel):
    token: str = Field(..., min_length=10)


class TokenRevokeRequest(BaseModel):
    jti: str = Field(..., min_length=1)
    expires_at: float


@router.post("/token")
def issue_jwt(payload: TokenIssueRequest) -> dict:
    """Issue a short-lived signed JWT."""
    token = jwt_auth_service.issue_token(**payload.model_dump())
    return {"access_token": token, "token_type": "bearer"}


@router.post("/verify")
def verify_jwt(payload: TokenVerifyRequest, response: Response) -> dict:
    """Verify JWT signature, expiry, kid, JTI revocation, and per-subject rate limit."""
    try:
        claims = jwt_auth_service.verify_token(payload.token)
    except AuthTokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    allowed, remaining, retry_after = rate_limiter.check(claims["sub"])
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after), "X-RateLimit-Remaining": "0"},
        )
    return {"valid": True, "claims": claims}


@router.post("/revoke")
def revoke_jwt(payload: TokenRevokeRequest) -> dict:
    """Revoke a token JTI until its natural expiration."""
    jwt_auth_service.revocation_store.revoke(payload.jti, payload.expires_at)
    return {"revoked": True, "jti": payload.jti}
