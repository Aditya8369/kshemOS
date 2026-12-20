"""Saved investigation views and reusable case filter presets service."""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Any, Optional

ALLOWED_FILTER_FIELDS = {"status", "severity", "category", "assignee", "date_from", "date_to"}
ALLOWED_SCOPES = {"personal", "team"}


@dataclass
class SavedView:
    view_id: str
    tenant_id: str
    name: str
    owner: str
    scope: str
    team_id: Optional[str]
    filters: dict[str, Any]
    created_at: str
    updated_at: str


class SavedViewService:
    """Manages validated personal and team-scoped investigation filter presets."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._views: dict[str, SavedView] = {}

    @staticmethod
    def _validate_filters(filters: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(filters, dict):
            raise ValueError("filters must be a JSON object")
        unknown = set(filters.keys()) - ALLOWED_FILTER_FIELDS
        if unknown:
            raise ValueError(f"Unsupported filter fields: {sorted(unknown)}")
        return {k: v for k, v in filters.items() if v is not None and v != ""}

    def create_view(
        self,
        *,
        tenant_id: str,
        name: str,
        owner: str,
        scope: str,
        team_id: Optional[str],
        filters: dict[str, Any],
    ) -> dict[str, Any]:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("View name is required")
        if scope not in ALLOWED_SCOPES:
            raise ValueError("scope must be 'personal' or 'team'")
        if scope == "team" and not team_id:
            raise ValueError("team_id is required for team-scoped views")
        validated = self._validate_filters(filters)
        now = datetime.now(timezone.utc).isoformat()
        view = SavedView(
            view_id=f"VW-{uuid.uuid4().hex[:10].upper()}",
            tenant_id=tenant_id,
            name=clean_name,
            owner=owner,
            scope=scope,
            team_id=team_id,
            filters=validated,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._views[view.view_id] = view
            return asdict(view)

    def list_views(self, *, tenant_id: str, actor: str, team_ids: Optional[set[str]] = None) -> list[dict[str, Any]]:
        teams = team_ids or set()
        with self._lock:
            return [
                asdict(v)
                for v in self._views.values()
                if v.tenant_id == tenant_id
                and ((v.scope == "personal" and v.owner == actor) or (v.scope == "team" and v.team_id in teams))
            ]

    def update_view(
        self,
        *,
        view_id: str,
        tenant_id: str,
        actor: str,
        name: Optional[str] = None,
        filters: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        with self._lock:
            view = self._views.get(view_id)
            if not view or view.tenant_id != tenant_id:
                raise KeyError("Saved view not found")
            if view.owner != actor:
                raise PermissionError("Only the view owner can modify this preset")
            if name is not None:
                clean_name = name.strip()
                if not clean_name:
                    raise ValueError("View name cannot be empty")
                view.name = clean_name
            if filters is not None:
                view.filters = self._validate_filters(filters)
            view.updated_at = datetime.now(timezone.utc).isoformat()
            return asdict(view)

    def delete_view(self, *, view_id: str, tenant_id: str, actor: str) -> dict[str, Any]:
        with self._lock:
            view = self._views.get(view_id)
            if not view or view.tenant_id != tenant_id:
                raise KeyError("Saved view not found")
            if view.owner != actor:
                raise PermissionError("Only the view owner can delete this preset")
            del self._views[view_id]
            return {"deleted": True, "view_id": view_id}


saved_view_service = SavedViewService()
