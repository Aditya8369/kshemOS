import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.timeline_annotations import AnnotationConflictError, TimelineAnnotationService


def test_create_edit_and_bookmark_ordering(tmp_path):
    svc = TimelineAnnotationService(database_url=f"sqlite:///{tmp_path / 'ta1.db'}")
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
    assert updated["version"] == 2
    listed = svc.list_annotations(tenant_id="t1", incident_id="INC-1", viewer="analyst-1")
    assert listed["total"] == 2
    assert listed["annotations"][0]["event_ref"] == "evt-1"


def test_tenant_isolation_and_permissions(tmp_path):
    svc = TimelineAnnotationService(database_url=f"sqlite:///{tmp_path / 'ta2.db'}")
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


def test_occ_conflict_soft_delete_tombstone_and_restart(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'ta_persist.db'}"
    s1 = TimelineAnnotationService(database_url=db_url)
    a = s1.create_annotation(
        tenant_id="t1",
        incident_id="INC-9",
        event_ref="e1",
        timestamp_iso="2026-12-16T11:00:00Z",
        category="observation",
        visibility="team",
        note="v1 note",
        bookmarked=False,
        creator="off-1",
    )
    s1.update_annotation(annotation_id=a["annotation_id"], tenant_id="t1", actor="off-1", note="v2 note", expected_version=1)
    with pytest.raises(AnnotationConflictError):
        s1.update_annotation(annotation_id=a["annotation_id"], tenant_id="t1", actor="off-1", note="stale", expected_version=1)

    s1.delete_annotation(annotation_id=a["annotation_id"], tenant_id="t1", actor="off-1")

    # Restart simulation: hidden by default, tombstone + edit history preserved for audit.
    s2 = TimelineAnnotationService(database_url=db_url)
    assert s2.list_annotations(tenant_id="t1", incident_id="INC-9", viewer="off-1")["total"] == 0
    audit = s2.list_annotations(tenant_id="t1", incident_id="INC-9", viewer="off-1", include_deleted=True)
    assert audit["total"] == 1
    assert audit["annotations"][0]["deleted"] is True
    assert audit["annotations"][0]["edit_history"][0]["previous_note"] == "v1 note"
