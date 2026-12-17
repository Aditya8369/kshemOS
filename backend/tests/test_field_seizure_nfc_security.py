"""Cryptographic protocol, replay defense, concurrency, and SQLite persistence tests for NFC Field Seizure."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

from app.models import NfcSealTokenRequest, NfcVerifyTokenRequest
from app.services import field_seizure as service


@pytest.fixture(autouse=True)
def clean_seizure(monkeypatch, tmp_path):
    db_file = tmp_path / "seizures.db"
    monkeypatch.setenv("KSHEMOS_SEIZURE_DB", str(db_file))
    service.configure_seizure_db(db_file)
    service.reset_field_seizure_store()
    yield
    service.reset_field_seizure_store()


def test_empty_cmac_rejected_on_seal_and_verify():
    seiz = "SEIZ-2026-DEL-01"
    tag_uid = "04:AA:BB:CC:11:22:33"
    ch = service.issue_nfc_challenge(seiz, tag_uid, "OFF-505", now=1000.0)

    # Empty CMAC must be rejected during sealing (no bypass)
    with pytest.raises(ValueError, match="Mandatory AES-128 CMAC signature"):
        service.seal_nfc_hardware_token(
            NfcSealTokenRequest(
                seizure_id=seiz,
                nfc_token_uid=tag_uid,
                challenge_nonce=ch.challenge_nonce,
                officer_badge="OFF-505",
                officer_name="Officer 505",
                cmac_signature="",
            ),
            now=1005.0,
        )

    # Valid seal with real AES-128 CMAC
    rec = service.get_field_seizure_record(seiz)
    sig = service.compute_aes_128_cmac(tag_uid, ch.challenge_nonce, rec.on_site_genesis_hash)
    sealed = service.seal_nfc_hardware_token(
        NfcSealTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_uid,
            challenge_nonce=ch.challenge_nonce,
            officer_badge="OFF-505",
            officer_name="Officer 505",
            cmac_signature=sig,
        ),
        now=1010.0,
    )
    assert sealed.cmac_verified is True

    # Empty CMAC during verification flags tamper & fails closed
    ch2 = service.issue_nfc_challenge(seiz, tag_uid, "OFF-505", now=1020.0)
    res_empty = service.verify_nfc_hardware_token(
        NfcVerifyTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_uid,
            challenge_nonce=ch2.challenge_nonce,
            verified_by_badge="LAB-1",
            cmac_signature="",
        ),
        now=1025.0,
    )
    assert res_empty.verified is False
    assert res_empty.tamper_flag is True


def test_single_use_nonce_replay_and_expiry_and_cross_uid_blocked():
    seiz = "SEIZ-2026-DEL-02"
    tag_a = "04:11:22:33:44:55:66"
    tag_b = "04:99:88:77:66:55:44"
    rec = service.get_field_seizure_record(seiz)

    ch = service.issue_nfc_challenge(seiz, tag_a, "OFF-1", ttl_seconds=60.0, now=2000.0)
    sig = service.compute_aes_128_cmac(tag_a, ch.challenge_nonce, rec.on_site_genesis_hash)

    # Cross-UID transplant fails
    with pytest.raises(ValueError, match="does not match seizure_id or tag_uid"):
        service.seal_nfc_hardware_token(
            NfcSealTokenRequest(
                seizure_id=seiz,
                nfc_token_uid=tag_b,
                challenge_nonce=ch.challenge_nonce,
                officer_badge="OFF-1",
                officer_name="Officer 1",
                cmac_signature=sig,
            ),
            now=2005.0,
        )

    # Expired challenge rejected and burned
    with pytest.raises(ValueError, match="expired"):
        service.seal_nfc_hardware_token(
            NfcSealTokenRequest(
                seizure_id=seiz,
                nfc_token_uid=tag_a,
                challenge_nonce=ch.challenge_nonce,
                officer_badge="OFF-1",
                officer_name="Officer 1",
                cmac_signature=sig,
            ),
            now=2065.0,
        )

    # Fresh challenge succeeds on verify #1, replay #2 fails as consumed
    ch_seal = service.issue_nfc_challenge(seiz, tag_a, "OFF-1", now=3000.0)
    sig_seal = service.compute_aes_128_cmac(tag_a, ch_seal.challenge_nonce, rec.on_site_genesis_hash)
    service.seal_nfc_hardware_token(
        NfcSealTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_a,
            challenge_nonce=ch_seal.challenge_nonce,
            officer_badge="OFF-1",
            officer_name="Officer 1",
            cmac_signature=sig_seal,
        ),
        now=3002.0,
    )

    ch_v = service.issue_nfc_challenge(seiz, tag_a, "LAB-1", now=3010.0)
    sig_v = service.compute_aes_128_cmac(tag_a, ch_v.challenge_nonce, rec.on_site_genesis_hash)
    v1 = service.verify_nfc_hardware_token(
        NfcVerifyTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_a,
            challenge_nonce=ch_v.challenge_nonce,
            verified_by_badge="LAB-1",
            cmac_signature=sig_v,
        ),
        now=3012.0,
    )
    assert v1.verified is True

    # Replay of same nonce fails closed
    v2 = service.verify_nfc_hardware_token(
        NfcVerifyTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_a,
            challenge_nonce=ch_v.challenge_nonce,
            verified_by_badge="LAB-1",
            cmac_signature=sig_v,
        ),
        now=3013.0,
    )
    assert v2.verified is False
    assert v2.tamper_flag is True
    assert "already been consumed" in (v2.tamper_reason or "")


def test_concurrent_single_use_challenge_only_allows_one_winner_and_persists_across_restart(tmp_path):
    db_file = tmp_path / "restart_nfc.db"
    service.configure_seizure_db(db_file)
    service.reset_field_seizure_store()

    seiz = "SEIZ-2026-DEL-02"
    tag_uid = "04:CC:DD:EE:FF:00:11"
    rec = service.get_field_seizure_record(seiz)
    ch_seal = service.issue_nfc_challenge(seiz, tag_uid, "OFF-9", now=4000.0)
    sig_seal = service.compute_aes_128_cmac(tag_uid, ch_seal.challenge_nonce, rec.on_site_genesis_hash)

    # Simulate process restart: wipe in-memory dicts & reload store pointing to same SQLite DB
    service._seizure_store.clear()
    service._custody_ledgers.clear()
    service._active_nfc_challenges.clear()
    service.configure_seizure_db(db_file)

    sealed = service.seal_nfc_hardware_token(
        NfcSealTokenRequest(
            seizure_id=seiz,
            nfc_token_uid=tag_uid,
            challenge_nonce=ch_seal.challenge_nonce,
            officer_badge="OFF-9",
            officer_name="Officer 9",
            cmac_signature=sig_seal,
        ),
        now=4005.0,
    )
    assert sealed.cmac_verified is True

    # Race two verify calls sharing the same single-use challenge nonce
    ch_race = service.issue_nfc_challenge(seiz, tag_uid, "LAB-RACE", now=4010.0)
    sig_race = service.compute_aes_128_cmac(tag_uid, ch_race.challenge_nonce, rec.on_site_genesis_hash)

    def attempt_verify(_: int):
        return service.verify_nfc_hardware_token(
            NfcVerifyTokenRequest(
                seizure_id=seiz,
                nfc_token_uid=tag_uid,
                challenge_nonce=ch_race.challenge_nonce,
                verified_by_badge="LAB-RACE",
                cmac_signature=sig_race,
            ),
            now=4012.0,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt_verify, range(2)))

    verified_count = sum(1 for r in results if r.verified)
    assert verified_count == 1
    assert sum(1 for r in results if r.tamper_flag) == 1


def test_strict_mode_requires_explicit_master_key(monkeypatch):
    monkeypatch.setenv("KSHEMOS_STRICT_AUTH_CONFIG", "1")
    monkeypatch.delenv("KSHEMOS_ALLOW_DEV_SECRET", raising=False)
    monkeypatch.delenv("KSHEMOS_NFC_MASTER_KEY", raising=False)
    with pytest.raises(ValueError, match="KSHEMOS_NFC_MASTER_KEY"):
        service.derive_tag_key("04:11:22")

    monkeypatch.setenv("KSHEMOS_NFC_MASTER_KEY", "prod-nfc-master-key-32-chars-min!")
    derived = service.derive_tag_key("04:11:22")
    assert len(derived) == 16
