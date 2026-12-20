# Integration credential broker

The broker stores credential metadata separately from an encrypted secret envelope. The database never stores a plaintext credential. Secret encryption keys are supplied out-of-band through deployment configuration and must not be committed to source control.

## Local development

Generate a Fernet key with Python:

```sh
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set `KSHEMOS_CREDENTIAL_FERNET_KEY` in the backend process environment and run the Alembic migration. The built-in `mock` provider validator is intended only for local tests and demos.

## Production

The current Fernet envelope provider is a local development adapter, not a managed KMS integration. Production mode explicitly rejects it. Production rollout must replace `get_secret_provider()` with an adapter backed by the organization's approved secret manager/KMS, with key rotation, access policies, and service identity binding. Set `KSHEMOS_CREDENTIAL_SECRET_PROVIDER` to a configured provider only after that adapter is installed; unknown providers fail closed. Never put the encryption key in the database, frontend build variables, or source control.

## Authentication and authorization

Credential operations require verified access-token claims `tenant_id` and `service_id`. Configure these claims only in the trusted token issuer or server-side `KSHEMOS_ACCESS_TOKENS` map. Do not accept tenant or service identity from request bodies or query parameters. Resolver calls are scoped to the token's tenant and calling service. Browser sessions must not be issued service identities.

## Lifecycle and auditing

Create validates the provider before activation. Rotation validates and stores the replacement before revoking the prior version. Revocation immediately prevents future resolution. Responses for list/get/create/rotate/revoke contain metadata only. Audit events contain actor, scope, action, outcome, and reason codes, never secret values or provider response bodies.

Register an integration-specific validator with `register_provider_validator(provider, validator)`. Validators must use strict network timeouts and return only a boolean; do not include secrets or raw provider errors in exceptions.
