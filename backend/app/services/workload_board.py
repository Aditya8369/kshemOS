"""Analyst workload board aggregation service with configurable ageing buckets."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

DEFAULT_AGEING_BUCKETS_HOURS = [
    ("0_4h", 0, 4),
    ("4_24h", 4, 24),
    ("24_72h", 24, 72),
    ("over_72h", 72, 10**9),
]


class WorkloadBoardService:
    """Computes unassigned counts, severity breakdown, ageing buckets, and responder load."""

    def compute_board(
        self,
        *,
        incidents: list[dict[str, Any]],
        now: Optional[datetime] = None,
        severity_filter: Optional[str] = None,
        team_filter: Optional[str] = None,
    ) -> dict[str, Any]:
        ref_now = now or datetime.now(timezone.utc)
        active = [
            inc
            for inc in incidents
            if inc.get("status") not in {"closed", "archived"}
            and (severity_filter is None or inc.get("severity") == severity_filter)
            and (team_filter is None or inc.get("team_id") == team_filter)
        ]

        unassigned_count = sum(1 for i in active if not i.get("assignee"))
        by_severity: dict[str, int] = {}
        by_responder: dict[str, int] = {}
        ageing_buckets = {label: 0 for label, _, _ in DEFAULT_AGEING_BUCKETS_HOURS}

        for inc in active:
            sev = str(inc.get("severity") or "medium")
            by_severity[sev] = by_severity.get(sev, 0) + 1
            assignee = inc.get("assignee")
            if assignee:
                by_responder[assignee] = by_responder.get(assignee, 0) + 1
            created_raw = inc.get("created_at")
            if created_raw:
                created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
                age_hours = max(0.0, (ref_now - created_dt).total_seconds() / 3600.0)
                for label, low, high in DEFAULT_AGEING_BUCKETS_HOURS:
                    if low <= age_hours < high:
                        ageing_buckets[label] += 1
                        break

        return {
            "refreshed_at": ref_now.isoformat(),
            "total_active": len(active),
            "unassigned_count": unassigned_count,
            "by_severity": by_severity,
            "by_responder": by_responder,
            "ageing_buckets": ageing_buckets,
        }


workload_board_service = WorkloadBoardService()
