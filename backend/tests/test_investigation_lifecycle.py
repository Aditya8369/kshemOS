import pytest

from app.services import incidents


@pytest.fixture(autouse=True)
def clean_incidents():
    incidents.reset()
    yield
    incidents.reset()


def create_case():
    return incidents.create_incident(
        category="other",
        description="Investigation lifecycle regression test",
        region="East Zone",
    )


def transition(case_id, state, role="commander", reason=None):
    return incidents.transition_investigation_lifecycle(
        case_id,
        state,
        actor_id="test-actor",
        actor_role=role,
        reason=reason,
        now=123456789,
    )


def test_valid_lifecycle_transitions_preserve_history():
    case = create_case()
    case_id = case["id"]

    transition(case_id, "under_investigation")
    transition(case_id, "resolved")
    archived = transition(case_id, "archived")

    assert archived["lifecycle_state"] == "archived"
    assert len(archived["lifecycle_history"]) == 3
    assert archived["lifecycle_history"][0]["from_state"] == "open"
    assert archived["lifecycle_history"][-1]["to_state"] == "archived"
    assert archived["lifecycle_history"][-1]["actor_id"] == "test-actor"


def test_invalid_transition_is_rejected():
    case = create_case()

    with pytest.raises(ValueError, match="Invalid lifecycle transition"):
        transition(case["id"], "archived")

    assert incidents.get_incident(case["id"])["lifecycle_state"] == "open"


def test_archived_case_cannot_be_modified():
    case = create_case()
    case_id = case["id"]

    transition(case_id, "under_investigation")
    transition(case_id, "resolved")
    transition(case_id, "archived")

    with pytest.raises(ValueError, match="read-only"):
        incidents.update_incident(case_id, {"notes": "Late edit"})

    assert incidents.get_incident(case_id)["lifecycle_state"] == "archived"


def test_reopening_requires_admin_and_reason():
    case = create_case()
    case_id = case["id"]

    transition(case_id, "under_investigation")
    transition(case_id, "resolved")
    transition(case_id, "archived")

    with pytest.raises(PermissionError):
        transition(case_id, "under_investigation", role="commander", reason="Review")

    with pytest.raises(ValueError, match="reason is required"):
        transition(case_id, "under_investigation", role="admin")

    reopened = transition(
        case_id,
        "under_investigation",
        role="admin",
        reason="New evidence received",
    )

    assert reopened["lifecycle_state"] == "under_investigation"
    assert len(reopened["lifecycle_history"]) == 4
    assert reopened["lifecycle_history"][-1]["reason"] == "New evidence received"
