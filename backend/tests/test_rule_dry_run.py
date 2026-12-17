import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.rule_dry_run import RuleDryRunService


def test_dry_run_before_after_comparison():
    svc = RuleDryRunService()
    res = svc.run_preview(
        rule_id="rule-kyc",
        baseline_version="1.0",
        draft_version="1.1",
        baseline_spec={"keywords": ["kyc"]},
        draft_spec={"keywords": ["kyc", "digital arrest"]},
        samples=[
            {"sample_id": "s1", "severity": "high", "text": "Update your kyc immediately"},
            {"sample_id": "s2", "severity": "critical", "text": "You are under digital arrest"},
            {"sample_id": "s3", "severity": "low", "text": "Hello friend"},
        ],
        actor="author-1",
        actor_role="rule_author",
    )
    assert res["baseline_matched_count"] == 1
    assert res["draft_matched_count"] == 2
    assert res["newly_matched_count"] == 1
    assert res["no_longer_matched_count"] == 0


def test_dry_run_permission_and_validation():
    svc = RuleDryRunService()
    with pytest.raises(PermissionError):
        svc.run_preview(
            rule_id="r1",
            baseline_version="1.0",
            draft_version="1.1",
            baseline_spec={"keywords": ["otp"]},
            draft_spec={"keywords": ["otp"]},
            samples=[],
            actor="citizen-1",
            actor_role="citizen",
        )
