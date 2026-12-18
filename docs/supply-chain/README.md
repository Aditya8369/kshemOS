# Supply-chain security

## Supported ecosystems

- Node.js: root and frontend package manifests and lockfiles.
- Python: backend requirements and development requirements.

## SBOM

Release candidates use SPDX 2.3 JSON. The SBOM is generated with Syft
through anchore/sbom-action and validated against
`policy/supply-chain-policy.json`.

The policy checks package versions, Package URLs, and blocked licenses.

## Vulnerability enforcement

Pull requests run GitHub Dependency Review. High and critical severity
dependency findings fail the review.

## Release provenance

Only the `release` published event runs the signing job. The job builds
the production frontend, assembles a release ZIP, generates a SHA-256
checksum, and creates:

- A GitHub-signed SLSA provenance attestation.
- A GitHub-signed SPDX SBOM attestation.

The signing job receives OIDC and attestation permissions. Pull-request
jobs do not receive these permissions.

## Verify a downloaded release

Install GitHub CLI and authenticate:

    gh auth login

Verify provenance and SBOM:

    .\scripts\verify_release.ps1 `
      -Artifact .\kshemOS-v1.0.0.zip `
      -Repository GoldRay19/kshemOS

Verify the SHA-256 checksum separately:

    Get-FileHash .\kshemOS-v1.0.0.zip -Algorithm SHA256

Compare the resulting hash with the published checksum file.

## Exceptions

Exceptions belong in `policy/exceptions.json`.

Each exception must include:

- package: package name or Package URL
- reason: documented justification
- approver: approving maintainer
- issue: review or tracking issue
- expires: ISO date (YYYY-MM-DD)

Expired or incomplete exceptions do not bypass policy violations.

## Dependency investigation

1. Inspect the release SBOM.
2. Identify the affected package and version.
3. Review the dependency source and vulnerability findings.
4. Check whether an approved, unexpired exception exists.
5. Update the dependency or submit a reviewed exception.
6. Regenerate and validate the SBOM.

## Regeneration

Run the SBOM generator in CI or locally with Syft:

    syft . -o spdx-json=sbom.spdx.json

Validate:

    python scripts/supply_chain_policy.py --sbom sbom.spdx.json

Release signing must happen in the trusted GitHub Actions release workflow.
Do not sign local builds or pull-request artifacts with release credentials.
