param(
    [Parameter(Mandatory=$true)]
    [string]$Artifact,

    [Parameter(Mandatory=$true)]
    [string]$Repository
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI is required. Install it from https://cli.github.com/"
}

if (-not (Test-Path $Artifact -PathType Leaf)) {
    throw "Artifact not found: $Artifact"
}

Write-Host "Verifying release provenance..."
gh attestation verify $Artifact --repo $Repository

if ($LASTEXITCODE -ne 0) {
    throw "Provenance verification failed."
}

Write-Host "Verifying SPDX SBOM attestation..."
gh attestation verify $Artifact `
    --repo $Repository `
    --predicate-type "https://spdx.dev/Document/v2.3"

if ($LASTEXITCODE -ne 0) {
    throw "SBOM attestation verification failed."
}

Write-Host "Release provenance and SBOM attestations verified."
