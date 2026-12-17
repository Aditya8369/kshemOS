import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.workload_board import WorkloadBoardService


def test_workload_board_aggregation():
    svc = WorkloadBoardService()
    now = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)
    board = svc.compute_board(
        incidents=[
            {"status": "open", "severity": "high", "assignee": None, "created_at": "2026-12-16T10:00:00Z"},
            {"status": "open", "severity": "critical", "assignee": "off-1", "created_at": "2026-12-14T10:00:00Z"},
            {"status": "closed", "severity": "low", "assignee": "off-1", "created_at": "2026-12-10T10:00:00Z"},
        ],
        now=now,
    )
    assert board["total_active"] == 2
    assert board["unassigned_count"] == 1
    assert board["by_responder"]["off-1"] == 1
    assert board["ageing_buckets"]["0_4h"] == 1
    assert board["ageing_buckets"]["24_72h"] == 1
