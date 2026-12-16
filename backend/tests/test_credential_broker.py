"""Security and lifecycle tests for the integration credential broker."""
import os
import pytest
from cryptography.fernet import Fernet
from fastapi import HTTPException
from app.services.credential_broker import FernetEnvelopeProvider, require_tenant, require_service, validate_replacement


def test_envelope_provider_never_persists_plaintext(monkeypatch):
    from app.services import credential_broker
    from app.services.credential_broker_models import CredentialSecretEnvelope
    from app.services.persistence import Base, _create_engine_for_url
    from sqlalchemy.orm import sessionmaker
    engine = _create_engine_for_url("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr("app.services.credential_broker.get_session", lambda: factory())
    monkeypatch.setenv("KSHEMOS_CREDENTIAL_FERNET_KEY", Fernet.generate_key().decode())
    provider = FernetEnvelopeProvider()
    provider.put("ref-1", "top-secret-value")
    with factory() as session:
        row = session.get(CredentialSecretEnvelope, "ref-1")
        assert b"top-secret-value" not in bytes(row.ciphertext)
    assert provider.get("ref-1") == "top-secret-value"
    provider.delete("ref-1")
    engine.dispose()


def test_tenant_and_service_claims_fail_closed():
    class Principal:
        tenant_id = None
        service_id = None
    with pytest.raises(HTTPException):
        require_tenant(Principal())
    with pytest.raises(HTTPException):
        require_service(Principal())


def test_provider_validation_is_explicit():
    validate_replacement("mock", "replacement")
    with pytest.raises(HTTPException):
        validate_replacement("unregistered-provider", "replacement")
