import pytest

from app.services.tenant_key_rotation import (
    KeyState,
    KeyUnavailableError,
    TenantKeyError,
    TenantKeyManager,
    TenantMismatchError,
)


def test_create_and_encrypt_decrypt():
    manager = TenantKeyManager()

    assert manager.create_tenant_key("tenant-a") == 1

    envelope = manager.encrypt("tenant-a", b"secret-data")

    assert envelope.key_version == 1
    assert manager.decrypt("tenant-a", envelope) == b"secret-data"


def test_rotation_preserves_old_key_decryption():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")

    old_envelope = manager.encrypt("tenant-a", b"old-data")
    new_version = manager.rotate_key("tenant-a")
    new_envelope = manager.encrypt("tenant-a", b"new-data")

    assert new_version == 2
    assert old_envelope.key_version == 1
    assert new_envelope.key_version == 2

    assert manager.decrypt("tenant-a", old_envelope) == b"old-data"
    assert manager.decrypt("tenant-a", new_envelope) == b"new-data"


def test_cross_tenant_decryption_is_rejected():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")
    manager.create_tenant_key("tenant-b")

    envelope = manager.encrypt("tenant-a", b"private-data")

    with pytest.raises(TenantMismatchError):
        manager.decrypt("tenant-b", envelope)


def test_revoked_key_cannot_decrypt():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")

    envelope = manager.encrypt("tenant-a", b"private-data")
    manager.rotate_key("tenant-a")
    manager.revoke_key("tenant-a", 1)

    with pytest.raises(KeyUnavailableError):
        manager.decrypt("tenant-a", envelope)


def test_active_key_cannot_be_revoked():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")

    with pytest.raises(TenantKeyError):
        manager.revoke_key("tenant-a", 1)


def test_duplicate_tenant_key_creation_is_rejected():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")

    with pytest.raises(TenantKeyError):
        manager.create_tenant_key("tenant-a")


def test_key_states_after_rotation():
    manager = TenantKeyManager()
    manager.create_tenant_key("tenant-a")
    manager.rotate_key("tenant-a")

    assert manager.get_key_states("tenant-a") == {
        1: KeyState.RETIRING.value,
        2: KeyState.ACTIVE.value,
    }


def test_invalid_tenant_is_rejected():
    manager = TenantKeyManager()

    with pytest.raises(TenantKeyError):
        manager.create_tenant_key(" ")
