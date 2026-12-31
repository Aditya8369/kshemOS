"""Focused unit tests for wallet_forensics Bech32, Base58Check, and watchlist lookups."""

from app.services.wallet_forensics import (
    CROSS_CHAIN_HOP_CUES,
    _verify_base58check,
    _verify_bech32_checksum,
    lookup_watchlist,
)


def test_cross_chain_cues_are_lowercased():
    assert "changenow" in CROSS_CHAIN_HOP_CUES
    assert all(cue == cue.lower() for cue in CROSS_CHAIN_HOP_CUES)


def test_case_insensitive_evm_watchlist_lookup():
    hit = lookup_watchlist("0x71C7656EC7AB88B098DEFB751B7401B5F6D8976F")
    assert hit is not None
    assert hit["cluster"] == "BRIDGE-HOP-09"
    assert lookup_watchlist("0x0000000000000000000000000000000000000000") is None


def test_bech32_checksum_verification():
    assert _verify_bech32_checksum("bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh") == "valid_bech32"
    assert _verify_bech32_checksum("bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlz") == "invalid_bech32_checksum"
    assert _verify_bech32_checksum("Bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh") == "invalid_bech32_mixed_case"


def test_base58check_guards_against_overflow():
    assert _verify_base58check("9" * 60) is False
