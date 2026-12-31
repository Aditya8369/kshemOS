import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.extension_manifest_scorer import score_extension_manifest  # noqa: E402


def test_overprivileged_manifest_scores_critical_with_deductions():
    manifest = {
        "name": "Super Coupon Helper",
        "manifest_version": 3,
        "permissions": ["clipboardRead", "webRequestBlocking", "cookies"],
        "host_permissions": ["<all_urls>"],
        "content_scripts": [{"matches": ["<all_urls>"], "run_at": "document_start"}],
    }
    snippets = [
        "const pw = document.querySelector(\"input[type='password']\"); eval(atob('YWJj'));",
    ]
    result = score_extension_manifest(manifest, script_snippets=snippets)

    assert result["risk_score"] == 100
    assert result["risk_band"] == "critical"
    assert result["block_recommended"] is True
    assert result["broad_script_injection"] is True
    assert len(result["deductions"]) == 4
    combo_ids = {c["id"] for c in result["combination_flags"]}
    assert "all_hosts_plus_clipboard_read" in combo_ids
    assert "all_hosts_plus_blocking_webrequest" in combo_ids
    assert "document_start_all_urls" in combo_ids
    rule_ids = {f["rule_id"] for f in result["script_findings"]}
    assert {"dynamic_eval", "obfuscated_encoding", "credential_field_scraping"} <= rule_ids


def test_benign_extension_scores_low():
    manifest = {
        "name": "Simple Focus Timer",
        "manifest_version": 3,
        "permissions": ["storage", "alarms", "activeTab"],
    }
    result = score_extension_manifest(manifest)

    assert result["risk_score"] < 25
    assert result["risk_band"] == "low"
    assert result["block_recommended"] is False
    assert result["malformed_fields"] == []
    assert result["unknown_permissions"] == []


def test_malformed_and_unknown_permissions_reported_explicitly():
    result = score_extension_manifest(
        {
            "manifest_version": 9,
            "permissions": ["customVendorPerm"],
            "host_permissions": "not-a-list",
        }
    )
    assert "name" in result["malformed_fields"]
    assert "manifest_version" in result["malformed_fields"]
    assert "host_permissions" in result["malformed_fields"]
    assert result["unknown_permissions"] == ["customVendorPerm"]

    with pytest.raises(ValueError):
        score_extension_manifest("invalid-manifest")  # type: ignore[arg-type]
