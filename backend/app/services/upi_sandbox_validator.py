"""Strict sandbox validator for upi://pay and upi://collect deep-link & QR intent payloads."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qsl, urlparse

_VPA_RE = re.compile(r"^[a-zA-Z0-9._-]{2,64}@[a-zA-Z0-9]{2,32}$")
_ALLOWED_PARAMS = {"pa", "pn", "am", "cu", "tn", "mode", "tr", "mc", "tid", "url", "orgid"}
_SUSPICIOUS_TOKENS = ("refund", "cashback", "prize", "lottery", "kyc", "verify", "scam", "fraud", "claim", "customs")


def validate_upi_sandbox(payload: str) -> dict[str, Any]:
    """Safely parse and validate a UPI deep-link URI without ever executing it."""
    raw = (payload or "").strip()
    if not raw or len(raw) > 2048:
        return {"valid": False, "intent_type": "invalid", "risk_score": 100, "warnings": ["Payload is empty or exceeds 2048 chars."]}

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    host = parsed.netloc.lower()
    if scheme != "upi" or host not in {"pay", "collect"}:
        return {
            "valid": False,
            "intent_type": "invalid",
            "risk_score": 90,
            "warnings": [f"Unsupported UPI scheme/action '{scheme}://{host}'. Expected upi://pay or upi://collect."],
        }

    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    params: dict[str, str] = {}
    warnings: list[str] = []
    risk_score = 0

    for k, v in pairs:
        lk = k.strip().lower()
        if lk in params:
            warnings.append(f"Duplicate query parameter '{lk}' rejected.")
            return {"valid": False, "intent_type": host, "risk_score": 85, "warnings": warnings}
        if lk not in _ALLOWED_PARAMS:
            warnings.append(f"Unexpected query parameter '{lk}'.")
            risk_score += 20
        params[lk] = v.strip()

    pa = params.get("pa", "")
    if not _VPA_RE.fullmatch(pa):
        warnings.append("Missing or malformed payee VPA ('pa').")
        return {"valid": False, "intent_type": host, "risk_score": 85, "warnings": warnings}

    cu = params.get("cu", "INR").upper()
    if cu != "INR":
        warnings.append(f"Unexpected currency '{cu}' (expected INR).")
        risk_score += 20

    am_str = params.get("am", "")
    amount: float | None = None
    if am_str:
        try:
            amount = float(am_str)
            if amount <= 0:
                raise ValueError("must be > 0")
        except ValueError:
            warnings.append(f"Invalid amount 'am={am_str}'.")
            return {"valid": False, "intent_type": host, "risk_score": 80, "warnings": warnings}

    if host == "collect":
        warnings.append("Collect request detected: approving deducts money from your account.")
        risk_score += 45

    combined = f"{pa} {params.get('pn', '')} {params.get('tn', '')}".lower()
    matched_tokens = sorted({tok for tok in _SUSPICIOUS_TOKENS if tok in combined})
    if matched_tokens:
        warnings.append(f"Suspicious refund/lure keywords detected: {', '.join(matched_tokens)}.")
        risk_score += min(45, 20 + 10 * len(matched_tokens))

    final_score = min(100, risk_score)
    risk_band = "critical" if final_score >= 70 else "high" if final_score >= 45 else "medium" if final_score >= 20 else "low"

    return {
        "valid": True,
        "intent_type": host,
        "risk_score": final_score,
        "risk_band": risk_band,
        "params": {
            "pa": pa,
            "pn": params.get("pn", ""),
            "am": amount,
            "cu": cu,
            "tn": params.get("tn", ""),
            "mode": params.get("mode", ""),
        },
        "warnings": warnings,
    }
