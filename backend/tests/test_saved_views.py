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


def assert_saved_view_isolated(service, view_id, tenant_id, actor):
    """Assert another tenant cannot read or mutate a saved view."""
    with pytest.raises(KeyError, match="not found"):
        service.update_view(
            view_id=view_id,
            tenant_id=tenant_id,
            actor=actor,
            name="Unauthorized change",
        )

    with pytest.raises(KeyError, match="not found"):
        service.delete_view(
            view_id=view_id,
            tenant_id=tenant_id,
            actor=actor,
        )


def test_saved_views_isolate_multiple_tenants_across_crud():
    svc = SavedViewService()

    tenant_a_view = svc.create_view(
        tenant_id="tenant-a",
        name="Tenant A investigation",
        owner="analyst-a",
        scope="personal",
        team_id=None,
        filters={"status": "open"},
    )
    tenant_b_view = svc.create_view(
        tenant_id="tenant-b",
        name="Tenant B investigation",
        owner="analyst-b",
        scope="personal",
        team_id=None,
        filters={"status": "closed"},
    )

    # List operations never expose another tenant's resources.
    assert [v["view_id"] for v in svc.list_views(
        tenant_id="tenant-a", actor="analyst-a"
    )] == [tenant_a_view["view_id"]]

    assert [v["view_id"] for v in svc.list_views(
        tenant_id="tenant-b", actor="analyst-b"
    )] == [tenant_b_view["view_id"]]

    # Cross-tenant detail/update/delete attempts fail closed.
    assert_saved_view_isolated(
        svc, tenant_a_view["view_id"], "tenant-b", "analyst-b"
    )
    assert_saved_view_isolated(
        svc, tenant_b_view["view_id"], "tenant-a", "analyst-a"
    )

    # Correct tenant can still update and delete its own resource.
    updated = svc.update_view(
        view_id=tenant_a_view["view_id"],
        tenant_id="tenant-a",
        actor="analyst-a",
        name="Updated investigation",
    )
    assert updated["name"] == "Updated investigation"

    deleted = svc.delete_view(
        view_id=tenant_b_view["view_id"],
        tenant_id="tenant-b",
        actor="analyst-b",
    )
    assert deleted["deleted"] is True


def test_saved_views_empty_tenant_context_does_not_expose_resources():
    svc = SavedViewService()
    view = svc.create_view(
        tenant_id="tenant-a",
        name="Private investigation",
        owner="analyst-a",
        scope="personal",
        team_id=None,
        filters={"status": "open"},
    )

    assert svc.list_views(tenant_id="", actor="analyst-a") == []
    assert_saved_view_isolated(svc, view["view_id"], "", "analyst-a")
