"""Regression #803: forensic HMAC keys must not fall back to hardcoded secrets in strict mode."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("KSHEMOS_AFFIDAVIT_HMAC_KEY", raising=False)
    monkeypatch.delenv("KSHEMOS_LEDGER_HMAC_KEY", raising=False)
    yield


def _strict(monkeypatch):
    monkeypatch.setenv("KSHEMOS_ENV", "production")


def test_merkle_manifest_requires_configured_key_in_strict_mode(monkeypatch):
    _strict(monkeypatch)
    from app.services import merkle_affidavit

    with pytest.raises(RuntimeError):
        merkle_affidavit.compile_signed_manifest(
            case_id="CASE-1", officer_badge_id="OFF-1", artifact_digests=["a" * 64]
        )
    with pytest.raises(RuntimeError):
        merkle_affidavit.verify_signed_manifest(
            manifest={"case_id": "CASE-1"}, detached_signature="x" * 64
        )


def test_merkle_manifest_uses_env_key_when_configured(monkeypatch):
    _strict(monkeypatch)
    monkeypatch.setenv("KSHEMOS_AFFIDAVIT_HMAC_KEY", "real-forensic-secret-32-bytes!!")
    from app.services import merkle_affidavit

    out = merkle_affidavit.compile_signed_manifest(
        case_id="CASE-1", officer_badge_id="OFF-1", artifact_digests=["a" * 64]
    )
    assert out["detached_signature"]
    # Signature computed with the OLD public constant must no longer verify.
    forged = "kshemos-dev-affidavit-key"
    assert not merkle_affidavit.verify_signed_manifest(
        manifest=out["manifest"], detached_signature=out["detached_signature"], secret=forged
    )
    assert merkle_affidavit.verify_signed_manifest(
        manifest=out["manifest"], detached_signature=out["detached_signature"]
    )


def test_ledger_requires_configured_key_in_strict_mode(monkeypatch):
    _strict(monkeypatch)
    from app.services.tamper_evident_ledger import TamperEvidentLedgerService

    with pytest.raises(RuntimeError):
        TamperEvidentLedgerService()


def test_ledger_uses_env_key_when_configured(monkeypatch):
    _strict(monkeypatch)
    monkeypatch.setenv("KSHEMOS_LEDGER_HMAC_KEY", "real-ledger-secret-32-bytes!!!!")
    from app.services.tamper_evident_ledger import TamperEvidentLedgerService

    svc = TamperEvidentLedgerService()
    assert svc._signing_secret == b"real-ledger-secret-32-bytes!!!!"
