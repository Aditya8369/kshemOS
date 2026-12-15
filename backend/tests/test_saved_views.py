import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.saved_views import SavedViewService


def test_saved_view_scopes_and_validation():
    svc = SavedViewService()
    v1 = svc.create_view(
        tenant_id="t1",
        name="High Severity Open",
        owner="analyst-1",
        scope="personal",
        team_id=None,
        filters={"status": "open", "severity": "high"},
    )
    assert len(svc.list_views(tenant_id="t1", actor="analyst-1")) == 1
    assert len(svc.list_views(tenant_id="t1", actor="analyst-2")) == 0
    with pytest.raises(ValueError):
        svc.create_view(
            tenant_id="t1",
            name="Bad",
            owner="analyst-1",
            scope="personal",
            team_id=None,
            filters={"unknown_field": "x"},
        )
    with pytest.raises(PermissionError):
        svc.delete_view(view_id=v1["view_id"], tenant_id="t1", actor="analyst-2")
