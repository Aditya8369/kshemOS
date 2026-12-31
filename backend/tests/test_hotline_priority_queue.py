import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.hotline_priority_queue import score_and_prioritize_hotline_sessions  # noqa: E402


def test_high_distress_preempts_routine_and_flags_sla_breach():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    sessions = [
        {
            "session_id": "routine-1",
            "transcript": "How do I update my profile address?",
            "silence_seconds": 0,
            "queued_at": (now - timedelta(seconds=120)).isoformat(),
        },
        {
            "session_id": "distress-1",
            "transcript": "They say digital arrest warrant and transfer now to safe account, help me!",
            "silence_seconds": 22,
            "queued_at": (now - timedelta(seconds=45)).isoformat(),
        },
        {
            "session_id": "silence-only-1",
            "transcript": "",
            "silence_seconds": 35,
            "queued_at": (now - timedelta(seconds=15)).isoformat(),
        },
    ]

    result = score_and_prioritize_hotline_sessions(sessions, reference_time=now)
    queue = result["queue"]

    assert queue[0]["session_id"] == "distress-1"
    assert queue[0]["priority_tier"] == "critical"
    assert queue[0]["sla_breached"] is True
    assert queue[-1]["session_id"] == "routine-1"
    silence_only = next(q for q in queue if q["session_id"] == "silence-only-1")
    assert silence_only["priority_tier"] != "critical"
    assert result["critical_count"] == 1
    assert result["sla_breach_count"] == 1


def test_deduplicates_sessions_and_enforces_queue_bound():
    now = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
    sessions = [
        {"session_id": "s1", "transcript": "help me", "queued_at": now.isoformat()},
        {"session_id": "s1", "transcript": "help me", "queued_at": now.isoformat()},
        {"session_id": "s2", "transcript": "routine question", "queued_at": now.isoformat()},
    ]
    result = score_and_prioritize_hotline_sessions(sessions, max_queue_size=1, reference_time=now)

    assert result["duplicates_ignored"] == 1
    assert result["total_queued"] == 1
    assert result["overflow_count"] == 1
    assert result["queue"][0]["session_id"] == "s1"
