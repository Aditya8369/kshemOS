"""Checksum-validating crypto wallet inspector.

Regex-only extraction (see ``syndicate_triage._extract_crypto_wallets``)
accepts any string that *looks* like a wallet address, including one with
a corrupted character or an address-poisoning lookalike that shares only
its first/last characters with the victim's real wallet. This module
verifies the checksums those formats actually carry:

- Base58Check (double-SHA256) for BTC legacy/P2SH and Tron addresses,
  including version-byte network identification.
- Bech32 (BIP-173) polymod checksum, HRP and witness-version checks
  for ``bc1...`` / ``tb1...`` addresses.
- EIP-55 mixed-case checksum for Ethereum/EVM addresses, using a
  dependency-free Keccak-256 implementation (``hashlib.sha3_256`` is
  NIST SHA-3, which is *not* Keccak and must not be used here).

Stdlib only. Nothing here talks to a blockchain: validity means the
address is well-formed and self-consistent, not that it is safe.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Optional

# --------------------------------------------------------------------------
# Keccak-256 (original Keccak padding 0x01, as used by Ethereum)
# --------------------------------------------------------------------------

_MASK64 = (1 << 64) - 1
_KECCAK_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A,
    0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
    0x8000000080008081, 0x8000000000008009, 0x000000000000008A,
    0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
    0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
    0x000000000000800A, 0x800000008000000A, 0x8000000080008081,
    0x8000000000008080, 0x0000000080000001, 0x8000000080008008,
]
_KECCAK_ROT = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]


def _rol64(value: int, shift: int) -> int:
    shift %= 64
    if shift == 0:
        return value & _MASK64
    return ((value << shift) | (value >> (64 - shift))) & _MASK64


def _keccak_f1600(state: list[int]) -> None:
    for rc in _KECCAK_RC:
        c = [
            state[x] ^ state[x + 5] ^ state[x + 10] ^ state[x + 15] ^ state[x + 20]
            for x in range(5)
        ]
        d = [c[(x - 1) % 5] ^ _rol64(c[(x + 1) % 5], 1) for x in range(5)]
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] ^= d[x]
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                b[y + 5 * ((2 * x + 3 * y) % 5)] = _rol64(
                    state[x + 5 * y], _KECCAK_ROT[x][y]
                )
        for x in range(5):
            for y in range(5):
                state[x + 5 * y] = (
                    b[x + 5 * y]
                    ^ ((~b[(x + 1) % 5 + 5 * y]) & b[(x + 2) % 5 + 5 * y])
                ) & _MASK64
        state[0] ^= rc


def keccak_256(data: bytes) -> bytes:
    """Keccak-256 digest (Ethereum flavour, *not* NIST SHA3-256)."""
    rate = 136  # 1088-bit rate for 256-bit output
    padded = bytearray(data)
    padded.append(0x01)
    while len(padded) % rate != rate - 1:
        padded.append(0x00)
    padded.append(0x80)
    state = [0] * 25
    for offset in range(0, len(padded), rate):
        block = padded[offset:offset + rate]
        for i in range(rate // 8):
            state[i] ^= int.from_bytes(block[i * 8:(i + 1) * 8], "little")
        _keccak_f1600(state)
    return b"".join(
        state[i].to_bytes(8, "little") for i in range(4)
    )


# --------------------------------------------------------------------------
# Base58Check (BTC legacy / P2SH, Tron)
# --------------------------------------------------------------------------

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {ch: i for i, ch in enumerate(_B58_ALPHABET)}

# version byte -> (network, address type)
_BASE58_VERSIONS = {
    0x00: ("BTC", "P2PKH (legacy)"),
    0x05: ("BTC", "P2SH"),
    0x6F: ("BTC-testnet", "P2PKH (legacy)"),
    0xC4: ("BTC-testnet", "P2SH"),
    0x41: ("TRON", "TRC-20 account"),
}


def _base58_decode(text: str) -> Optional[bytes]:
    if not text or any(ch not in _B58_INDEX for ch in text):
        return None
    value = 0
    for ch in text:
        value = value * 58 + _B58_INDEX[ch]
    leading = len(text) - len(text.lstrip("1"))
    body = value.to_bytes((value.bit_length() + 7) // 8, "big") if value else b""
    return b"\x00" * leading + body


def _inspect_base58check(address: str) -> Optional[dict[str, Any]]:
    raw = _base58_decode(address)
    if raw is None or len(raw) != 25:  # 1 version + 20 hash + 4 checksum
        return None
    payload, checksum = raw[:-4], raw[-4:]
    expected = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    version = payload[0]
    network, addr_type = _BASE58_VERSIONS.get(
        version, ("unknown", f"unknown version byte 0x{version:02x}")
    )
    checksum_valid = checksum == expected
    return {
        "network": network,
        "address_type": addr_type,
        "format": "base58check",
        "checksum_valid": checksum_valid,
        "valid": checksum_valid and network != "unknown",
    }


# --------------------------------------------------------------------------
# Bech32 (BIP-173, BTC segwit v0)
# --------------------------------------------------------------------------

_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_INDEX = {ch: i for i, ch in enumerate(_BECH32_CHARSET)}


def _bech32_polymod(values: list[int]) -> int:
    generators = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for value in values:
        top = chk >> 25
        chk = ((chk & 0x1FFFFFF) << 5) ^ value
        for i, gen in enumerate(generators):
            if (top >> i) & 1:
                chk ^= gen
    return chk


def _inspect_bech32(address: str) -> Optional[dict[str, Any]]:
    lowered = address.lower()
    if not (lowered.startswith("bc1") or lowered.startswith("tb1")):
        return None
    if address != lowered and address != address.upper():
        return {
            "network": "BTC", "address_type": "segwit", "format": "bech32",
            "checksum_valid": False, "valid": False,
            "detail": "Bech32 addresses must be all lower-case or all upper-case.",
        }
    if len(lowered) > 90 or "1" not in lowered:
        return None
    hrp, _, data_part = lowered.rpartition("1")
    if hrp not in ("bc", "tb") or len(data_part) < 6:
        return None
    if any(ch not in _BECH32_INDEX for ch in data_part):
        return {
            "network": "BTC", "address_type": "segwit", "format": "bech32",
            "checksum_valid": False, "valid": False,
            "detail": "Contains characters outside the Bech32 charset.",
        }
    data = [_BECH32_INDEX[ch] for ch in data_part]
    hrp_expanded = [ord(ch) >> 5 for ch in hrp] + [0] + [ord(ch) & 31 for ch in hrp]
    checksum_valid = _bech32_polymod(hrp_expanded + data) == 1
    witness_version = data[0]
    # segwit v0 programs are 20 (P2WPKH) or 32 (P2WSH) bytes; the data
    # part encodes version + program in 5-bit groups plus 6 checksum chars.
    program_chars = len(data) - 1 - 6
    addr_type = {32: "P2WPKH (segwit v0)", 52: "P2WSH (segwit v0)"}.get(
        program_chars, "segwit"
    )
    valid = checksum_valid and witness_version == 0 and program_chars in (32, 52)
    return {
        "network": "BTC" if hrp == "bc" else "BTC-testnet",
        "address_type": addr_type,
        "format": "bech32",
        "checksum_valid": checksum_valid,
        "valid": valid,
    }


# --------------------------------------------------------------------------
# Ethereum / EVM (EIP-55)
# --------------------------------------------------------------------------

_EVM_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


def eip55_checksum_address(address: str) -> str:
    """Return the EIP-55 checksummed form of a 0x-prefixed EVM address."""
    body = address[2:].lower() if address.lower().startswith("0x") else address.lower()
    digest = keccak_256(body.encode("ascii")).hex()
    out = []
    for ch, nibble in zip(body, digest):
        out.append(ch.upper() if ch in "abcdef" and int(nibble, 16) >= 8 else ch)
    return "0x" + "".join(out)


def _inspect_evm(address: str) -> Optional[dict[str, Any]]:
    if not _EVM_RE.match(address):
        return None
    body = address[2:]
    checksummed = eip55_checksum_address(address)
    if body == body.lower() or body == body.upper():
        return {
            "network": "ETH/EVM", "address_type": "account (ERC-20/EVM)",
            "format": "hex", "checksum_valid": None, "valid": True,
            "checksummed_address": checksummed,
            "detail": (
                "Address carries no EIP-55 checksum (all one case), so a "
                "typo or swapped character cannot be detected."
            ),
        }
    checksum_valid = address == checksummed
    return {
        "network": "ETH/EVM", "address_type": "account (ERC-20/EVM)",
        "format": "hex (EIP-55)", "checksum_valid": checksum_valid,
        "valid": checksum_valid, "checksummed_address": checksummed,
    }


# --------------------------------------------------------------------------
# Address-poisoning lookalike detection
# --------------------------------------------------------------------------

def _similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    same = sum(1 for x, y in zip(a, b) if x == y)
    return same / max(len(a), len(b))


def check_poisoning(candidate: str, trusted: str) -> dict[str, Any]:
    """Flag a candidate that mimics a trusted address's head/tail.

    Poisoning attacks seed a victim's history with an address sharing
    the first and last few characters of a real one, betting the victim
    copies it without checking the middle.
    """
    cand = (candidate or "").strip()
    trust = (trusted or "").strip()
    # EVM addresses are case-insensitive apart from the checksum.
    norm_c = cand.lower() if cand.lower().startswith("0x") else cand
    norm_t = trust.lower() if trust.lower().startswith("0x") else trust
    if not cand or not trust:
        return {"checked": False, "is_lookalike": False, "identical": False}
    if norm_c == norm_t:
        return {
            "checked": True, "is_lookalike": False, "identical": True,
            "detail": "Candidate is identical to the trusted address.",
        }
    prefix = 0
    for x, y in zip(norm_c, norm_t):
        if x != y:
            break
        prefix += 1
    suffix = 0
    for x, y in zip(reversed(norm_c), reversed(norm_t)):
        if x != y:
            break
        suffix += 1
    # Wallets typically display ~4-6 head/tail characters.
    is_lookalike = prefix >= 4 and suffix >= 4
    return {
        "checked": True,
        "is_lookalike": is_lookalike,
        "identical": False,
        "shared_prefix_chars": prefix,
        "shared_suffix_chars": suffix,
        "similarity": round(_similarity(norm_c, norm_t), 3),
        "detail": (
            "Shares the first "
            f"{prefix} and last {suffix} characters with the trusted "
            "address but is NOT the same address — classic "
            "address-poisoning pattern. Do not send funds."
            if is_lookalike else
            "Differs from the trusted address in the characters wallets "
            "normally display."
        ),
    }


# --------------------------------------------------------------------------
# Public inspection API
# --------------------------------------------------------------------------

def inspect_wallet(address: str, trusted_address: Optional[str] = None) -> dict[str, Any]:
    """Validate one wallet address and score its risk."""
    cleaned = (address or "").strip().strip(".,;:()[]<>\"'")
    if not cleaned:
        raise ValueError("Wallet address cannot be empty")
    if len(cleaned) > 128:
        raise ValueError("Wallet address is implausibly long")

    result = (
        _inspect_evm(cleaned)
        or _inspect_bech32(cleaned)
        or _inspect_base58check(cleaned)
    )
    flags: list[dict[str, str]] = []
    if result is None:
        result = {
            "network": "unknown", "address_type": "unrecognised",
            "format": "unknown", "checksum_valid": False, "valid": False,
        }
        flags.append({
            "code": "UNRECOGNISED_FORMAT", "severity": "high",
            "title": "Not a recognised BTC / Tron / EVM address",
            "detail": "The string does not match any supported wallet format.",
        })
    elif result["checksum_valid"] is False:
        flags.append({
            "code": "INVALID_CHECKSUM", "severity": "critical",
            "title": "Checksum verification failed",
            "detail": (
                "This address looks plausible but its embedded checksum "
                "does not verify — at least one character is wrong or "
                "was altered. Funds sent here are likely unrecoverable."
            ),
        })
    elif result["checksum_valid"] is None:
        flags.append({
            "code": "NO_CHECKSUM", "severity": "medium",
            "title": "No checksum present",
            "detail": result.get("detail", ""),
        })

    poisoning = check_poisoning(cleaned, trusted_address or "")
    if poisoning.get("is_lookalike"):
        flags.append({
            "code": "ADDRESS_POISONING_LOOKALIKE", "severity": "critical",
            "title": "Lookalike of the trusted address (poisoning pattern)",
            "detail": poisoning["detail"],
        })

    score = 0
    for flag in flags:
        score += {"critical": 60, "high": 35, "medium": 20, "low": 5}[flag["severity"]]
    score = min(100, score)
    band = (
        "critical" if score >= 60 else
        "high" if score >= 35 else
        "medium" if score >= 20 else "low"
    )
    recommendation = {
        "critical": "DO NOT SEND. Verify the address through a trusted channel, character by character.",
        "high": "Do not send until the sender re-confirms this exact address on a trusted channel.",
        "medium": "Address is well-formed but unchecksummed — compare it in full against a trusted source before sending.",
        "low": "Checksum verifies. That only proves the address is well-formed, not that it belongs to who you think — still confirm the recipient.",
    }[band]

    return {
        "address": cleaned,
        "valid": bool(result["valid"]),
        "network": result["network"],
        "address_type": result["address_type"],
        "format": result["format"],
        "checksum_valid": result["checksum_valid"],
        "checksummed_address": result.get("checksummed_address"),
        "poisoning": poisoning,
        "risk_score": score,
        "risk_band": band,
        "recommendation": recommendation,
        "flags": flags,
    }


# Candidate patterns for free-text extraction. Deliberately permissive:
# candidates are then checksum-verified, so near-miss/corrupted addresses
# in a scam message are reported as invalid instead of silently dropped.
_CANDIDATE_PATTERNS = [
    re.compile(r"\b0x[0-9a-fA-F]{40}\b"),
    re.compile(r"\b(?:bc1|tb1)[ac-hj-np-z02-9]{11,71}\b", re.IGNORECASE),
    re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b"),
    re.compile(r"\b[13][1-9A-HJ-NP-Za-km-z]{25,34}\b"),
]

_PRESSURE_KEYWORDS = (
    "urgent", "immediately", "do not tell", "don't tell", "secret",
    "recharge", "deposit now", "limited time", "account will be frozen",
    "account will be blocked", "arrest", "verify now", "last chance",
)


def extract_wallets(text: str, trusted_address: Optional[str] = None) -> dict[str, Any]:
    """Extract and checksum-verify every wallet candidate in free text."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Text cannot be empty")
    if len(cleaned) > 50000:
        raise ValueError("Text is too long to inspect (max 50000 characters)")

    seen: set[str] = set()
    wallets: list[dict[str, Any]] = []
    for pattern in _CANDIDATE_PATTERNS:
        for match in pattern.finditer(cleaned):
            candidate = match.group(0)
            key = candidate.lower() if candidate.lower().startswith("0x") else candidate
            if key in seen:
                continue
            seen.add(key)
            wallets.append(inspect_wallet(candidate, trusted_address))

    lowered = cleaned.lower()
    pressure = [kw for kw in _PRESSURE_KEYWORDS if kw in lowered]
    invalid = [w for w in wallets if not w["valid"]]
    lookalikes = [w for w in wallets if w["poisoning"].get("is_lookalike")]

    score = 0
    if wallets:
        score += 25
    if invalid:
        score += 35
    if lookalikes:
        score += 40
    if pressure and wallets:
        score += 25
    score = min(100, score)
    band = (
        "critical" if score >= 70 else
        "high" if score >= 45 else
        "medium" if score >= 25 else "low"
    )
    return {
        "wallet_count": len(wallets),
        "valid_count": len(wallets) - len(invalid),
        "invalid_count": len(invalid),
        "lookalike_count": len(lookalikes),
        "pressure_keywords": pressure,
        "risk_score": score,
        "risk_band": band,
        "recommendation": (
            "This message asks for crypto under pressure and/or contains "
            "invalid or lookalike addresses. Do not send funds; report it "
            "on 1930 / cybercrime.gov.in."
            if band in ("critical", "high") else
            "No invalid or lookalike wallet addresses found. Still confirm "
            "any recipient through a trusted channel before sending."
        ),
        "wallets": wallets,
    }
