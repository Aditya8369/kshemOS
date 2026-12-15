import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.timeline_annotations import TimelineAnnotationService


def test_create_edit_and_bookmark_ordering():
    svc = TimelineAnnotationService()
    a1 = svc.create_annotation(
        tenant_id="t1",
        incident_id="INC-1",
        event_ref="evt-2",
        timestamp_iso="2026-12-16T10:05:00Z",
        category="observation",
        visibility="team",
        note="Initial observation",
        bookmarked=True,
        creator="analyst-1",
    )
    svc.create_annotation(
        tenant_id="t1",
        incident_id="INC-1",
        event_ref="evt-1",
        timestamp_iso="2026-12-16T10:00:00Z",
        category="escalation",
        visibility="team",
        note="Earlier escalation",
        bookmarked=False,
        creator="analyst-2",
    )
    updated = svc.update_annotation(
        annotation_id=a1["annotation_id"],
        tenant_id="t1",
        actor="analyst-1",
        note="Updated observation",
    )
    assert len(updated["edit_history"]) == 1
    listed = svc.list_annotations(tenant_id="t1", incident_id="INC-1", viewer="analyst-1")
    assert listed["total"] == 2
    assert listed["annotations"][0]["event_ref"] == "evt-1"


def test_tenant_isolation_and_permissions():
    svc = TimelineAnnotationService()
    a1 = svc.create_annotation(
        tenant_id="t1",
        incident_id="INC-1",
        event_ref=None,
        timestamp_iso="2026-12-16T10:00:00Z",
        category="hypothesis",
        visibility="private",
        note="Private note",
        bookmarked=False,
        creator="analyst-1",
    )
    assert svc.list_annotations(tenant_id="t1", incident_id="INC-1", viewer="analyst-2")["total"] == 0
    assert svc.list_annotations(tenant_id="t2", incident_id="INC-1", viewer="analyst-1")["total"] == 0
    with pytest.raises(PermissionError):
        svc.update_annotation(annotation_id=a1["annotation_id"], tenant_id="t1", actor="analyst-2", note="Hijack")
