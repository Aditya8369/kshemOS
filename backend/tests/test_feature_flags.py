import pytest

from app.services.feature_flags import (
    FeatureFlagError,
    FeatureFlagService,
)


def test_create_and_evaluate_flag():
    service = FeatureFlagService()
    service.set_flag("new_dashboard", True, "development")

    assert service.is_enabled("new_dashboard", "development") is True
    assert service.is_enabled("new_dashboard", "production") is False


def test_update_flag_records_history():
    service = FeatureFlagService()
    service.set_flag("new_dashboard", False, actor="admin")
    service.set_flag("new_dashboard", True, actor="admin")

    history = service.history("new_dashboard")

    assert len(history) == 2
    assert history[1]["previous_value"] is False
    assert history[1]["new_value"] is True


def test_invalid_flag_name_is_rejected():
    service = FeatureFlagService()

    with pytest.raises(FeatureFlagError):
        service.set_flag("invalid flag!", True)


def test_invalid_environment_is_rejected():
    service = FeatureFlagService()

    with pytest.raises(FeatureFlagError):
        service.set_flag("new_dashboard", True, "unknown")


def test_history_is_isolated_from_internal_state():
    service = FeatureFlagService()
    service.set_flag("new_dashboard", True)

    history = service.history()
    history[0]["actor"] = "modified"

    assert service.history()[0]["actor"] == "system"
