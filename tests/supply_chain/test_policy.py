import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from supply_chain_policy import validate


def make_sbom(package):
    return {
        "spdxVersion": "SPDX-2.3",
        "SPDXID": "SPDXRef-DOCUMENT",
        "creationInfo": {"creators": ["Tool: test"], "created": "2026-12-17T00:00:00Z"},
        "packages": [package],
    }


def package(name="safe-package", license_id="MIT"):
    return {
        "name": name,
        "SPDXID": "SPDXRef-Package",
        "versionInfo": "1.0.0",
        "licenseDeclared": license_id,
        "externalRefs": [{
            "referenceCategory": "PACKAGE-MANAGER",
            "referenceType": "purl",
            "referenceLocator": "pkg:pypi/safe-package@1.0.0",
        }],
    }


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def test_valid_sbom_passes(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    write_json(sbom, make_sbom(package()))
    write_json(policy, {
        "blocked_licenses": [],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    errors, _ = validate(sbom, policy)
    assert errors == []


def test_blocked_license_fails(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    write_json(sbom, make_sbom(package(license_id="GPL-3.0-only")))
    write_json(policy, {
        "blocked_licenses": ["GPL-3.0-only"],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    errors, _ = validate(sbom, policy)
    assert any("blocked license" in error for error in errors)


def test_missing_version_fails(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    item = package()
    item.pop("versionInfo")
    write_json(sbom, make_sbom(item))
    write_json(policy, {
        "blocked_licenses": [],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    errors, _ = validate(sbom, policy)
    assert any("missing package version" in error for error in errors)


def test_missing_purl_fails(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    item = package()
    item["externalRefs"] = []
    write_json(sbom, make_sbom(item))
    write_json(policy, {
        "blocked_licenses": [],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    errors, _ = validate(sbom, policy)
    assert any("missing Package URL" in error for error in errors)


def test_expired_exception_is_rejected(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    exceptions = tmp_path / "exceptions.json"
    write_json(sbom, make_sbom(package(license_id="GPL-3.0-only")))
    write_json(policy, {
        "blocked_licenses": ["GPL-3.0-only"],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    write_json(exceptions, {
        "exceptions": [{
            "package": "safe-package",
            "reason": "Temporary review",
            "approver": "maintainer",
            "issue": "#465",
            "expires": "2020-01-01",
        }]
    })
    errors, _ = validate(sbom, policy, exceptions)
    assert any("expired" in error for error in errors)


def test_missing_provenance_metadata_fails(tmp_path):
    sbom = tmp_path / "sbom.json"
    policy = tmp_path / "policy.json"
    data = make_sbom(package())
    data.pop("creationInfo")
    write_json(sbom, data)
    write_json(policy, {
        "blocked_licenses": [],
        "require_package_versions": True,
        "require_package_identifiers": True,
    })
    errors, _ = validate(sbom, policy)
    assert any("creation metadata" in error for error in errors)

def test_exactly_pinned_requirements_pass(tmp_path):
    from supply_chain_policy import find_unpinned_requirements

    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        "fastapi==0.115.0\npytest==9.2.0\n# comment\n",
        encoding="utf-8",
    )

    assert find_unpinned_requirements(requirements) == []


def test_unpinned_requirements_fail(tmp_path):
    from supply_chain_policy import find_unpinned_requirements

    requirements = tmp_path / "requirements.txt"
    requirements.write_text(
        "openai\nSQLAlchemy>=2.0,<3.0\n",
        encoding="utf-8",
    )

    errors = find_unpinned_requirements(requirements)

    assert len(errors) == 2
    assert any("openai" in error for error in errors)


def test_missing_requirements_file_fails(tmp_path):
    from supply_chain_policy import find_unpinned_requirements

    errors = find_unpinned_requirements(
        tmp_path / "missing-requirements.txt"
    )

    assert len(errors) == 1
    assert "does not exist" in errors[0]

def test_high_vulnerability_fails_high_threshold(tmp_path):
    from supply_chain_policy import validate_vulnerability_report

    report = tmp_path / "trivy.json"
    report.write_text(json.dumps({
        "Results": [{
            "Vulnerabilities": [{
                "VulnerabilityID": "CVE-2026-1234",
                "PkgName": "example",
                "Severity": "HIGH",
            }]
        }]
    }), encoding="utf-8")

    errors = validate_vulnerability_report(report, "high")
    assert any("CVE-2026-1234" in error for error in errors)


def test_low_vulnerability_passes_high_threshold(tmp_path):
    from supply_chain_policy import validate_vulnerability_report

    report = tmp_path / "trivy.json"
    report.write_text(json.dumps({
        "Results": [{
            "Vulnerabilities": [{
                "VulnerabilityID": "CVE-2026-1234",
                "PkgName": "example",
                "Severity": "LOW",
            }]
        }]
    }), encoding="utf-8")

    assert validate_vulnerability_report(report, "high") == []

def test_sbom_diff_reports_added_removed_and_changed(tmp_path):
    from sbom_diff import compare_sboms

    previous = tmp_path / "previous.json"
    current = tmp_path / "current.json"

    def make_package(name, version):
        return {
            "name": name,
            "versionInfo": version,
            "externalRefs": [{
                "referenceType": "purl",
                "referenceLocator": f"pkg:pypi/{name}@{version}",
            }],
        }

    previous.write_text(json.dumps({
        "packages": [
            make_package("alpha", "1.0"),
            make_package("beta", "1.0"),
            make_package("gamma", "1.0"),
        ]
    }), encoding="utf-8")

    current.write_text(json.dumps({
        "packages": [
            make_package("alpha", "1.0"),
            make_package("beta", "2.0"),
            make_package("delta", "1.0"),
        ]
    }), encoding="utf-8")

    result = compare_sboms(previous, current)

    assert [item["name"] for item in result["added"]] == ["delta"]
    assert [item["name"] for item in result["removed"]] == ["gamma"]
    assert result["changed"][0]["name"] == "beta"
    assert result["unchanged_count"] == 1
