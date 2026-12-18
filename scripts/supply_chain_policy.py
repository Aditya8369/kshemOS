#!/usr/bin/env python3
"""Validate SPDX SBOMs against the repository supply-chain policy."""

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path


def load_json(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        return json.load(stream)



def find_unpinned_requirements(requirements_path):
    """Return active requirements that are not pinned to exact versions."""
    unpinned = []
    path = Path(requirements_path)

    if not path.is_file():
        return [f"{path}: requirements file does not exist."]

    for line_number, raw_line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), 1
    ):
        line = raw_line.strip()

        if not line or line.startswith("#") or line.startswith("-"):
            continue

        requirement = line.split(";", 1)[0].strip()

        if not requirement:
            continue

        if "==" not in requirement or re.search(r"===|~=|!=|<=|>=", requirement):
            unpinned.append(
                f"{path}:{line_number}: dependency is not exactly pinned: {line}"
            )

    return unpinned



SEVERITY_LEVELS = {
    "UNKNOWN": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def validate_vulnerability_report(report_path, minimum_severity="high"):
    """Reject vulnerabilities at or above the configured severity."""
    report = load_json(report_path)
    threshold = SEVERITY_LEVELS.get(minimum_severity.upper())

    if threshold is None:
        raise ValueError(f"Invalid minimum severity: {minimum_severity}")

    errors = []

    for result in report.get("Results", []):
        for vulnerability in result.get("Vulnerabilities") or []:
            severity = str(vulnerability.get("Severity", "UNKNOWN")).upper()

            if severity not in SEVERITY_LEVELS:
                errors.append(
                    f"Unknown vulnerability severity: {severity}"
                )
                continue

            if SEVERITY_LEVELS[severity] >= threshold:
                vulnerability_id = vulnerability.get(
                    "VulnerabilityID", "unknown"
                )
                package = vulnerability.get("PkgName", "unknown")
                errors.append(
                    f"{package}: {vulnerability_id} severity {severity}."
                )

    return errors


def validate(sbom_path, policy_path, exceptions_path=None, today=None, requirements_paths=None):
    errors = []
    warnings = []
    sbom = load_json(sbom_path)
    policy = load_json(policy_path)

    if sbom.get("spdxVersion") != "SPDX-2.3":
        errors.append("SBOM must use SPDX-2.3.")

    if not sbom.get("SPDXID") or not sbom.get("creationInfo"):
        errors.append("SBOM is missing document identity or creation metadata.")

    packages = sbom.get("packages")
    if not isinstance(packages, list) or not packages:
        errors.append("SBOM must contain at least one package.")
        packages = []

    exceptions = []
    exception_path = Path(exceptions_path or policy.get("exceptions_file", ""))
    if exception_path.is_file():
        exceptions = load_json(exception_path).get("exceptions", [])

    today = today or dt.date.today()
    approved = set()

    for exception in exceptions:
        required = ("package", "reason", "approver", "issue", "expires")
        if any(not exception.get(field) for field in required):
            errors.append("An exception is missing required approval metadata.")
            continue
        try:
            expiry = dt.date.fromisoformat(exception["expires"])
        except ValueError:
            errors.append(f"Invalid exception expiry: {exception['expires']}")
            continue
        if expiry < today:
            errors.append(
                f"Exception for {exception['package']} expired on {expiry}."
            )
            continue
        approved.add(exception["package"])

    blocked = {item.lower() for item in policy.get("blocked_licenses", [])}

    for package in packages:
        name = package.get("name", "<unnamed>")
        version = package.get("versionInfo")
        identifiers = package.get("externalRefs", [])
        purls = [
            ref.get("referenceLocator", "")
            for ref in identifiers
            if ref.get("referenceType") == "purl"
        ]
        license_value = package.get("licenseConcluded") or package.get(
            "licenseDeclared"
        )

        # Syft represents the scanned source directory as a package named ".".
        # It is an artifact container, not a third-party dependency, so it has
        # no release version or Package URL to validate. Keep enforcing both
        # requirements for actual dependency packages.
        is_source_root = name == "." and not version and not purls

        if not is_source_root and policy.get("require_package_versions") and not version:
            errors.append(f"{name}: missing package version.")

        if not is_source_root and policy.get("require_package_identifiers") and not purls:
            errors.append(f"{name}: missing Package URL (purl).")

        if license_value and license_value.lower() in blocked:
            if name not in approved and not any(
                purl in approved for purl in purls
            ):
                errors.append(f"{name}: blocked license {license_value}.")

    return errors, warnings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sbom", required=True)
    parser.add_argument(
        "--policy", default="policy/supply-chain-policy.json"
    )
    parser.add_argument("--exceptions")
    parser.add_argument("--vulnerability-report")
    parser.add_argument("--requirements", action="append", dest="requirements_paths")
    args = parser.parse_args()

    try:
        errors, warnings = validate(
            args.sbom, args.policy, args.exceptions,
            requirements_paths=args.requirements_paths
        )
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        print(f"Supply-chain validation failed: {exc}", file=sys.stderr)
        return 2

    if args.vulnerability_report:
        try:
            errors.extend(
                validate_vulnerability_report(
                    args.vulnerability_report,
                    load_json(args.policy).get("minimum_severity", "high"),
                )
            )
        except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
            print(f"Vulnerability report validation failed: {exc}", file=sys.stderr)
            return 2

    for warning in warnings:
        print(f"WARNING: {warning}")

    for error in errors:
        print(f"ERROR: {error}")

    if errors:
        print(f"Policy rejected SBOM: {len(errors)} violation(s).")
        return 1

    print("Supply-chain SBOM policy passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
