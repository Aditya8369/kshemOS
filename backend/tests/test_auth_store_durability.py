"""Regression #1041: default auth store must be durable, not :memory:."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest


def test_default_store_is_file_backed_and_revocation_survives_restart(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'auth.db'}")
    monkeypatch.delenv("KSHEMOS_AUTH_DB", raising=False)

    from app.services.auth_store import PersistentAuthStore

    s1 = PersistentAuthStore()
    assert s1.db_path != ":memory:"
    s1.revoke_jti("jti-123", expires_at=9_999_999_999, revoked_by="test")

    # Fresh instance on same config = process restart.
    s2 = PersistentAuthStore()
    assert s2.is_jti_revoked("jti-123") is True
    assert s2.is_jti_revoked("jti-other") is False
