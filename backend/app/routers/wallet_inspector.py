"""API for checksum-validated crypto wallet inspection."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.wallet_inspector import extract_wallets, inspect_wallet

router = APIRouter(prefix="/api/wallet", tags=["Wallet Inspector"])


class WalletInspectRequest(BaseModel):
    address: str = Field(..., min_length=10, max_length=128)
    trusted_address: str | None = Field(default=None, max_length=128)


class WalletExtractRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=50000)
    trusted_address: str | None = Field(default=None, max_length=128)


@router.post("/inspect")
def inspect_wallet_endpoint(body: WalletInspectRequest):
    """Verify one address's checksum; optionally check poisoning."""
    try:
        return inspect_wallet(body.address, body.trusted_address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/extract")
def extract_wallets_endpoint(body: WalletExtractRequest):
    """Extract and verify every wallet candidate in a message/transcript."""
    try:
        return extract_wallets(body.text, body.trusted_address)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
