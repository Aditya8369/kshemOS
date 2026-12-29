import hashlib
import re

EVM_PATTERN = re.compile(r"^0x[a-fA-F0-9]{40}$")
TRON_PATTERN = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
BTC_BECH32_PATTERN = re.compile(r"^(bc1)[ac-hj-np-z02-9]{25,87}$", re.I)
BTC_BASE58_PATTERN = re.compile(r"^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$")

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

LOCAL_WATCHLIST = {
    "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb": {
        "chain": "TRON (TRC-20)",
        "risk_level": "critical",
        "label": "Known P2P Cash-Out Aggregator",
        "cluster": "MULE-USDT-CLUSTER-04",
        "notes": "Linked to multiple task-scam and digital-arrest USDT consolidations.",
    },
    "0x71c7656ec7ab88b098defb751b7401b5f6d8976f": {
        "chain": "EVM (Ethereum/BSC/Polygon)",
        "risk_level": "high",
        "label": "Cross-Chain Bridge Router (Flagged)",
        "cluster": "BRIDGE-HOP-09",
        "notes": "Observed rapid swaps from stolen stablecoins into privacy pools.",
    },
    "bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh": {
        "chain": "Bitcoin (Bech32)",
        "risk_level": "high",
        "label": "Reported Ransomware / Sextortion Sink",
        "cluster": "BTC-EXTORT-12",
        "notes": "Flagged in multiple extortion and phishing complaint packets.",
    },
}

P2P_ESCROW_KEYWORDS = [
    "usdt trc20",
    "trc-20",
    "binance p2p",
    "release crypto",
    "no bank remark",
    "do not write crypto",
    "third party payment",
    "escrow release",
    "buy usdt",
    "send hash",
    "txid",
    "okx p2p",
    "bybit",
    "kucoin",
    "cross-chain",
    "bridge to",
    "swap to monero",
    "xmr",
    "tornado",
    "mixer",
    "tumbler",
]

CROSS_CHAIN_HOP_CUES = [
    "bridge",
    "swap",
    "tron to eth",
    "eth to btc",
    "erc20 to trc20",
    "trc20 to erc20",
    "changenow",
    "fixedfloat",
    "sideshift",
    "cross-chain",
]

_BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
_BECH32_CONST = 1
_BECH32M_CONST = 0x2BC830A3


def _bech32_polymod(values: list[int]) -> int:
    generator = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for value in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ value
        for i in range(5):
            chk ^= generator[i] if ((top >> i) & 1) else 0
    return chk


def _bech32_hrp_expand(hrp: str) -> list[int]:
    return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]


def _verify_bech32_checksum(address: str) -> str:
    if not isinstance(address, str):
        return "invalid_bech32_checksum"
    if address != address.lower() and address != address.upper():
        return "invalid_bech32_mixed_case"
    lowered = address.lower()
    pos = lowered.rfind("1")
    if pos < 1 or pos + 7 > len(lowered):
        return "invalid_bech32_checksum"
    hrp = lowered[:pos]
    data_part = lowered[pos + 1 :]
    try:
        data = [_BECH32_CHARSET.index(c) for c in data_part]
    except ValueError:
        return "invalid_bech32_checksum"
    const = _bech32_polymod(_bech32_hrp_expand(hrp) + data)
    if const == _BECH32_CONST:
        return "valid_bech32"
    if const == _BECH32M_CONST:
        return "valid_bech32m"
    return "invalid_bech32_checksum"


def lookup_watchlist(address: str) -> dict | None:
    """Case-insensitive watchlist lookup for EVM/Bech32 addresses; case-sensitive for Base58."""
    clean = (address or "").strip()
    if not clean:
        return None
    if clean in LOCAL_WATCHLIST:
        return LOCAL_WATCHLIST[clean]
    if EVM_PATTERN.match(clean) or BTC_BECH32_PATTERN.match(clean):
        lowered = clean.lower()
        for key, entry in LOCAL_WATCHLIST.items():
            if key.lower() == lowered:
                return entry
    return None


def _verify_base58check(address: str) -> bool:
    num = 0
    for ch in address:
        idx = BASE58_ALPHABET.find(ch)
        if idx == -1:
            return False
        num = num * 58 + idx
        if num.bit_length() > 200:
            return False

    try:
        raw = num.to_bytes(25, byteorder="big")
    except OverflowError:
        return False
    if len(raw) != 25:
        return False
    leading_zeros = len(address) - len(address.lstrip("1"))
    if leading_zeros > 0 and not raw.startswith(b"\x00" * leading_zeros):
        return False

    payload, checksum = raw[:-4], raw[-4:]
    digest = hashlib.sha256(hashlib.sha256(payload).digest()).digest()
    return digest[:4] == checksum


def _detect_chain_and_format(address: str) -> dict:
    clean = (address or "").strip()
    if EVM_PATTERN.match(clean):
        hex_body = clean[2:]
        is_mixed = hex_body != hex_body.lower() and hex_body != hex_body.upper()
        return {
            "chain": "EVM (Ethereum / BSC / Polygon)",
            "format": "Hex-40",
            "is_valid_format": True,
            "checksum_status": "eip55_mixed_case_present" if is_mixed else "valid_hex_no_case_checksum",
        }
    if TRON_PATTERN.match(clean):
        checksum_ok = False
        try:
            checksum_ok = _verify_base58check(clean)
        except Exception:
            checksum_ok = False
        return {
            "chain": "TRON (TRC-20)",
            "format": "Base58Check",
            "is_valid_format": True,
            "checksum_status": "valid_base58check" if checksum_ok else "invalid_base58check",
        }
    if BTC_BECH32_PATTERN.match(clean):
        is_uniform_case = clean == clean.lower() or clean == clean.upper()
        return {
            "chain": "Bitcoin (Native SegWit / Bech32)",
            "format": "Bech32",
            "is_valid_format": is_uniform_case,
            "checksum_status": "valid_bech32_syntax" if is_uniform_case else "mixed_case_bech32_error",
        }
    if BTC_BASE58_PATTERN.match(clean):
        checksum_ok = False
        try:
            checksum_ok = _verify_base58check(clean)
        except Exception:
            checksum_ok = False
        return {
            "chain": "Bitcoin (Legacy / P2SH Base58)",
            "format": "Base58Check",
            "is_valid_format": True,
            "checksum_status": "valid_base58check" if checksum_ok else "invalid_base58check",
        }

    return {
        "chain": "Unknown / Unsupported",
        "format": "Unrecognized",
        "is_valid_format": False,
        "checksum_status": "invalid",
    }


def screen_crypto_wallet_and_notes(
    wallet_address: str,
    context_notes: str = "",
    tx_hash: str = "",
) -> dict:
    clean_addr = (wallet_address or "").strip()
    if not clean_addr:
        raise ValueError("Provide a blockchain wallet address to screen.")

    chain_info = _detect_chain_and_format(clean_addr)
    lower_addr = clean_addr.lower()
    lower_notes = f"{context_notes} {tx_hash}".lower()

    watchlist_match = None
    for watch_addr, meta in LOCAL_WATCHLIST.items():
        if watch_addr.lower() == lower_addr:
            watchlist_match = {"address": watch_addr, **meta}
            break

    risk_score = 0
    flags = []

    if not chain_info["is_valid_format"]:
        risk_score += 20
        flags.append(
            {
                "code": "INVALID_WALLET_FORMAT",
                "severity": "medium",
                "title": "Unrecognized or Malformed Wallet Format",
                "detail": "Address does not match standard EVM, TRON TRC-20, or Bitcoin Bech32/Base58 formats.",
            }
        )
    elif chain_info["checksum_status"] == "invalid_base58check":
        risk_score += 25
        flags.append(
            {
                "code": "CHECKSUM_MISMATCH",
                "severity": "high",
                "title": "Base58Check Integrity Check Failed",
                "detail": "Address contains a typo or tampered character; checksum does not verify.",
            }
        )

    if watchlist_match:
        risk_score += 65 if watchlist_match["risk_level"] == "critical" else 50
        flags.append(
            {
                "code": "LOCAL_WATCHLIST_HIT",
                "severity": watchlist_match["risk_level"],
                "title": f"Local Watchlist Match: {watchlist_match['label']}",
                "detail": f"Cluster {watchlist_match['cluster']} — {watchlist_match['notes']}",
            }
        )

    p2p_hits = sorted({kw for kw in P2P_ESCROW_KEYWORDS if kw in lower_notes})
    if p2p_hits:
        risk_score += min(35, 15 + len(p2p_hits) * 6)
        flags.append(
            {
                "code": "HIGH_RISK_P2P_ESCROW_INSTRUCTIONS",
                "severity": "high",
                "title": "High-Risk P2P / Off-Ramp Escrow Instructions",
                "detail": f"Detected cash-out or bank-evasion cues: {', '.join(p2p_hits)}.",
            }
        )

    hop_hits = sorted({kw for kw in CROSS_CHAIN_HOP_CUES if kw.lower() in lower_notes})
    if hop_hits:
        risk_score += 25
        flags.append(
            {
                "code": "CROSS_CHAIN_HOP_INDICATOR",
                "severity": "critical",
                "title": "Cross-Chain Bridge / Mixer Hop Detected",
                "detail": f"Detected obfuscation/bridging cues ({', '.join(hop_hits)}). Flag for expedited VASP subpoena packet.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        subpoena_ready = True
        recommendation = (
            "CRITICAL CASH-OUT RISK. Include this address, chain type, and transaction hash in an urgent "
            "VASP/Exchange freeze & KYC subpoena packet under 1930 / FIU-IND coordination."
        )
    elif clamped_score >= 35:
        risk_band = "high"
        subpoena_ready = True
        recommendation = (
            "Elevated P2P laundering indicators. Preserve chat instructions and verify on an official block explorer before disbursing funds."
        )
    else:
        risk_band = "low"
        subpoena_ready = False
        recommendation = (
            "No local watchlist hits or P2P laundering cues matched. Always verify recipient identity before irreversible crypto transfers."
        )

    return {
        "wallet_address": clean_addr,
        "tx_hash": (tx_hash or "").strip() or None,
        "chain_analysis": chain_info,
        "watchlist_match": watchlist_match,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "subpoena_priority": subpoena_ready,
        "p2p_cues": p2p_hits,
        "cross_chain_cues": hop_hits,
        "recommendation": recommendation,
        "flags": flags,
    }