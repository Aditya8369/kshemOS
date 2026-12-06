"""Unit tests for screen-share & remote-access guard."""

from app.services.remote_tool_signatures import evaluate_remote_risk


def test_anydesk_plus_banking_screenshare_is_critical():
    res = evaluate_remote_risk(
        active_url="https://onlinesbi.sbi/retail",
        screen_share_active=True,
        detected_processes_or_downloads=["AnyDesk.exe"],
    )
    assert res["verdict"] == "critical"
    assert res["panic_overlay_recommended"] is True
    assert "anydesk" in res["matched_tools"]


def test_normal_browsing_is_safe():
    res = evaluate_remote_risk(
        active_url="https://example.com",
        screen_share_active=False,
        detected_processes_or_downloads=[],
    )
    assert res["verdict"] == "safe"
    assert res["risk_score"] == 0
