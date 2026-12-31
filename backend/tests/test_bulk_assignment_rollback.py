import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.bulk_assignment import BulkAssignmentService, PreviewStaleError  # noqa: E402


def test_dry_run_preview_returns_diffs_without_mutating_state():
    svc = BulkAssignmentService(database_url="sqlite:///:memory:")
    preview = svc.preview(
        tenant_id="t1",
        incident_ids=["INC-101", "INC-101", "INC-103"],
        target_responder="officer-b",
        actor_role="supervisor",
    )

    assert preview["eligible_count"] == 1
    assert preview["ineligible_count"] == 1
    assert "duplicate_incident_id:INC-101" in preview["validation_warnings"]
    assert "status_closed:INC-103" in preview["validation_warnings"]
    items = {i["incident_id"]: i for i in preview["items"]}
    assert items["INC-101"]["current_assignee"] is None
    assert items["INC-101"]["after_assignee"] == "officer-b"
    assert svc._incidents["INC-101"]["assignee"] is None


def test_all_or_nothing_aborts_leaving_all_incidents_unchanged():
    svc = BulkAssignmentService(database_url="sqlite:///:memory:")

    with pytest.raises(ValueError, match="ALL_OR_NOTHING"):
        svc.apply(
            tenant_id="t1",
            incident_ids=["INC-101", "INC-103"],
            target_responder="officer-b",
            idempotency_key="idem-aon-1",
            actor_id="sup-1",
            actor_role="supervisor",
            mode="ALL_OR_NOTHING",
        )

    assert svc._incidents["INC-101"]["assignee"] is None
    assert svc._incidents["INC-103"]["assignee"] == "officer-b"
    assert svc._audit_log == []


def test_commit_failure_rolls_back_in_memory_mutations():
    svc = BulkAssignmentService(database_url="sqlite:///:memory:")
    orig_open = svc._open_session

    class FailingSession:
        def __init__(self, inner):
            self._inner = inner

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self._inner.close()

        def execute(self, *args, **kwargs):
            return self._inner.execute(*args, **kwargs)

        def add(self, *args, **kwargs):
            return self._inner.add(*args, **kwargs)

        def commit(self):
            raise RuntimeError("simulated DB failure")

        def rollback(self):
            self._inner.rollback()

    svc._open_session = lambda: FailingSession(orig_open())

    with pytest.raises(RuntimeError, match="simulated DB failure"):
        svc.apply(
            tenant_id="t1",
            incident_ids=["INC-101", "INC-102"],
            target_responder="officer-b",
            idempotency_key="idem-rollback-1",
            actor_id="sup-1",
            actor_role="supervisor",
            mode="ALL_OR_NOTHING",
        )

    assert svc._incidents["INC-101"]["assignee"] is None
    assert svc._incidents["INC-102"]["assignee"] == "officer-a"
    assert svc._audit_log == []
