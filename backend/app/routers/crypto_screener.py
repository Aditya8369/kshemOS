from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.wallet_forensics import (
    LOCAL_WATCHLIST,
    screen_crypto_wallet_and_notes,
)

router = APIRouter(prefix="/api/crypto", tags=["Crypto Wallet & P2P Screener"])


class WalletScreenRequest(BaseModel):
    wallet_address: str = Field(..., min_length=6, max_length=120)
    context_notes: str = Field(default="", max_length=4000)
    tx_hash: str = Field(default="", max_length=128)


@router.get("/watchlist")
def get_local_watchlist():
    return {
        "count": len(LOCAL_WATCHLIST),
        "entries": [
            {"address": addr, **meta} for addr, meta in LOCAL_WATCHLIST.items()
        ],
    }


@router.post("/screen")
def screen_wallet_endpoint(body: WalletScreenRequest):
    try:
        return screen_crypto_wallet_and_notes(
            wallet_address=body.wallet_address,
            context_notes=body.context_notes,
            tx_hash=body.tx_hash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc