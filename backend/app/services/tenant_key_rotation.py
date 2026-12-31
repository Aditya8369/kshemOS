"""Tenant-scoped versioned encryption key lifecycle."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum

from cryptography.fernet import Fernet, InvalidToken


class KeyState(str, Enum):
    ACTIVE = "active"
    RETIRING = "retiring"
    REVOKED = "revoked"


class TenantKeyError(Exception):
    """Base exception for tenant key lifecycle errors."""


class TenantMismatchError(TenantKeyError):
    pass


class KeyUnavailableError(TenantKeyError):
    pass


@dataclass(frozen=True)
class KeyEnvelope:
    tenant_id: str
    key_version: int
    ciphertext: bytes


@dataclass
class TenantKey:
    version: int
    material: bytes = field(repr=False)
    state: KeyState = KeyState.ACTIVE


class TenantKeyManager:
    """Thread-safe tenant-isolated versioned key manager."""

    def __init__(self):
        self._keys: dict[str, dict[int, TenantKey]] = {}
        self._lock = threading.RLock()

    @staticmethod
    def _validate_tenant(tenant_id: str) -> str:
        if not isinstance(tenant_id, str) or not tenant_id.strip():
            raise TenantKeyError("A valid tenant identity is required")
        return tenant_id.strip()

    def create_tenant_key(self, tenant_id: str) -> int:
        tenant_id = self._validate_tenant(tenant_id)

        with self._lock:
            if tenant_id in self._keys:
                raise TenantKeyError("Tenant keys already exist")

            self._keys[tenant_id] = {
                1: TenantKey(1, Fernet.generate_key())
            }
            return 1

    def rotate_key(self, tenant_id: str) -> int:
        tenant_id = self._validate_tenant(tenant_id)

        with self._lock:
            keys = self._keys.get(tenant_id)
            if not keys:
                raise KeyUnavailableError("Tenant key not found")

            active = [
                key for key in keys.values()
                if key.state == KeyState.ACTIVE
            ]
            if len(active) != 1:
                raise KeyUnavailableError("Exactly one active key is required")

            active[0].state = KeyState.RETIRING
            version = max(keys) + 1
            keys[version] = TenantKey(
                version, Fernet.generate_key()
            )
            return version

    def encrypt(self, tenant_id: str, plaintext: bytes) -> KeyEnvelope:
        tenant_id = self._validate_tenant(tenant_id)

        if not isinstance(plaintext, bytes):
            raise TenantKeyError("Plaintext must be bytes")

        with self._lock:
            keys = self._keys.get(tenant_id)
            if not keys:
                raise KeyUnavailableError("Tenant key not found")

            active = [
                key for key in keys.values()
                if key.state == KeyState.ACTIVE
            ]
            if len(active) != 1:
                raise KeyUnavailableError("Active key unavailable")

            key = active[0]
            ciphertext = Fernet(key.material).encrypt(plaintext)

            return KeyEnvelope(
                tenant_id=tenant_id,
                key_version=key.version,
                ciphertext=ciphertext,
            )

    def decrypt(self, tenant_id: str, envelope: KeyEnvelope) -> bytes:
        tenant_id = self._validate_tenant(tenant_id)

        if envelope.tenant_id != tenant_id:
            raise TenantMismatchError("Tenant scope mismatch")

        with self._lock:
            key = self._keys.get(tenant_id, {}).get(
                envelope.key_version
            )

            if key is None or key.state == KeyState.REVOKED:
                raise KeyUnavailableError("Encryption key unavailable")

            try:
                return Fernet(key.material).decrypt(envelope.ciphertext)
            except InvalidToken:
                raise TenantKeyError(
                    "Envelope authentication failed"
                ) from None

    def revoke_key(self, tenant_id: str, version: int) -> None:
        tenant_id = self._validate_tenant(tenant_id)

        with self._lock:
            key = self._keys.get(tenant_id, {}).get(version)
            if key is None:
                raise KeyUnavailableError("Tenant key not found")

            if key.state == KeyState.ACTIVE:
                raise TenantKeyError(
                    "Rotate the active key before revocation"
                )

            key.state = KeyState.REVOKED

    def get_key_states(self, tenant_id: str) -> dict[int, str]:
        tenant_id = self._validate_tenant(tenant_id)

        with self._lock:
            keys = self._keys.get(tenant_id, {})
            return {
                version: key.state.value
                for version, key in keys.items()
            }
