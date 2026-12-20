import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.routers.wallet_inspector import router
from app.services.wallet_inspector import (
    check_poisoning,
    eip55_checksum_address,
    extract_wallets,
    inspect_wallet,
    keccak_256,
)

BTC_LEGACY = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"  # genesis block coinbase
BTC_P2SH = "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"
BTC_BECH32 = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"  # BIP-173 example
TRON = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"  # USDT TRC-20 contract
EVM = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"  # EIP-55 spec example


def test_keccak_256_empty_vector():
    # Keccak-256("") — differs from NIST SHA3-256("").
    assert keccak_256(b"").hex() == (
        "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    )


@pytest.mark.parametrize(
    "address,network",
    [
        (BTC_LEGACY, "BTC"),
        (BTC_P2SH, "BTC"),
        (BTC_BECH32, "BTC"),
        (BTC_BECH32.upper(), "BTC"),
        (TRON, "TRON"),
        (EVM, "ETH/EVM"),
        # Remaining EIP-55 specification examples.
        ("0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359", "ETH/EVM"),
        ("0xdbF03B407c01E7cD3CBea99509d93f8DDDC8C6FB", "ETH/EVM"),
        ("0xD1220A0cf47c7B9Be7A2E6BA89F429762e7b9aDb", "ETH/EVM"),
    ],
)
def test_known_valid_addresses_verify(address, network):
    result = inspect_wallet(address)
    assert result["valid"] is True
    assert result["checksum_valid"] is True
    assert result["network"] == network
    assert result["risk_band"] == "low"
    assert result["flags"] == []


@pytest.mark.parametrize(
    "address",
    [
        "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb",   # last char altered
        "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLz",
        "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5",
        "bc1Qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4",  # mixed-case bech32
        "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6u",
        "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD",   # EIP-55 case flipped
    ],
)
def test_single_character_corruption_fails_checksum(address):
    result = inspect_wallet(address)
    assert result["valid"] is False
    assert result["checksum_valid"] is False
    assert result["risk_band"] == "critical"
    assert result["flags"][0]["code"] == "INVALID_CHECKSUM"


def test_unchecksummed_evm_address_is_valid_but_flagged():
    result = inspect_wallet(EVM.lower())
    assert result["valid"] is True
    assert result["checksum_valid"] is None
    assert result["checksummed_address"] == EVM
    assert [f["code"] for f in result["flags"]] == ["NO_CHECKSUM"]


def test_eip55_round_trip():
    assert eip55_checksum_address(EVM.lower()) == EVM


def test_unrecognised_and_empty_addresses():
    result = inspect_wallet("not-a-wallet-address")
    assert result["valid"] is False
    assert result["flags"][0]["code"] == "UNRECOGNISED_FORMAT"
    with pytest.raises(ValueError):
        inspect_wallet("   ")


def test_poisoning_lookalike_is_critical():
    lookalike = "0x5aAe00000000000000000000000000000001BeAed"
    result = inspect_wallet(lookalike, trusted_address=EVM)
    assert result["poisoning"]["is_lookalike"] is True
    assert result["risk_band"] == "critical"
    assert "ADDRESS_POISONING_LOOKALIKE" in [f["code"] for f in result["flags"]]


def test_identical_and_unrelated_addresses_are_not_lookalikes():
    assert check_poisoning(EVM, EVM)["identical"] is True
    other = check_poisoning(
        "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359", EVM
    )
    assert other["is_lookalike"] is False


def test_extract_wallets_from_scam_message():
    text = (
        f"URGENT: deposit USDT to {TRON} immediately, do not tell anyone. "
        f"Backup wallet {EVM}. Ignore the old one "
        "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb."
    )
    result = extract_wallets(text)
    assert result["wallet_count"] == 3
    assert result["valid_count"] == 2
    assert result["invalid_count"] == 1
    assert "urgent" in result["pressure_keywords"]
    assert result["risk_band"] == "critical"


def test_extract_wallets_deduplicates_and_handles_clean_text():
    result = extract_wallets(f"my wallet is {TRON}, again {TRON}")
    assert result["wallet_count"] == 1
    clean = extract_wallets("hello, no wallets here")
    assert clean["wallet_count"] == 0
    assert clean["risk_band"] == "low"
    with pytest.raises(ValueError):
        extract_wallets("")


def test_wallet_routes():
    app = FastAPI()
    app.include_router(router)
    client = TestClient(app)

    ok = client.post("/api/wallet/inspect", json={"address": TRON})
    assert ok.status_code == 200
    assert ok.json()["network"] == "TRON"
    assert ok.json()["valid"] is True

    bad = client.post(
        "/api/wallet/inspect",
        json={"address": "0x5aAe00000000000000000000000000000001BeAed",
              "trusted_address": EVM},
    )
    assert bad.status_code == 200
    assert bad.json()["risk_band"] == "critical"

    extracted = client.post(
        "/api/wallet/extract", json={"text": f"send to {BTC_BECH32} now"}
    )
    assert extracted.status_code == 200
    assert extracted.json()["wallet_count"] == 1
