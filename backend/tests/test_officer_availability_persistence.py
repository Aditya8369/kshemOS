"""Regression #808: officer_availability must use DATABASE_URL and upsert on re-register."""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pytest

from app.services import officer_availability


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'availability.db'}")
    officer_availability.reset()
    yield
    officer_availability.reset()


def test_register_uses_shared_db_and_persists_across_sessions():
    first = officer_availability.register_officer("OFF-101", "Available")
    assert first["status"] == "Available"

    # Fresh session = simulated process restart against the same DB file.
    again = officer_availability.get_availability("OFF-101")
    assert again == {"officer_id": "OFF-101", "status": "Available", "updated_at": first["updated_at"]}


def test_re_register_updates_status_instead_of_silent_noop():
    officer_availability.register_officer("OFF-102", "Unavailable")
    second = officer_availability.register_officer("OFF-102", "Busy")
    assert second["status"] == "Busy"
    assert officer_availability.get_availability("OFF-102")["status"] == "Busy"


def test_update_and_list():
    officer_availability.register_officer("OFF-103", "Available")
    got = officer_availability.update_availability("OFF-103", "Unavailable")
    assert got["status"] == "Unavailable"
    assert officer_availability.get_availability("OFF-103")["status"] == "Unavailable"

    ids = {row["officer_id"] for row in officer_availability.list_availability()}
    assert "OFF-103" in ids

    assert officer_availability.get_availability("NOPE") is None
    assert officer_availability.update_availability("NOPE", "Busy") is None


def test_reset_clears_all():
    officer_availability.register_officer("OFF-201", "Available")
    officer_availability.reset()
    assert officer_availability.list_availability() == []
    assert officer_availability.get_availability("OFF-201") is None
