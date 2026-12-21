"""Regression tests for offline incident batch validation."""

import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models import SyncBatchRequest
from app.routers.incidents import sync_batch
from app.security import Principal
from app.services import incidents
from app.services.persistence import IncidentRecord


ADMIN = Principal(role="admin", subject="batch-test")
CREATE = {
    "queue_id": "create",
    "action": "create",
    "local_incident_id": "draft",
    "create_payload": {"category": "other", "description": "Field report", "region": "West Zone"},
    "client_timestamp": 1,
}


def update(key, index, version=1):
    return {
        "queue_id": f"update-{index}",
        "action": "update",
        "incident_id": key,
        "changes": {"status": "triaged"},
        "expected_version": version,
        "client_timestamp": index + 2,
    }


class BatchLookupTests(unittest.TestCase):
    def setUp(self):
        feed = patch.object(incidents, "get_feed", side_effect=AssertionError("Full feed loaded"))
        feed.start()
        self.addCleanup(feed.stop)

    def test_validation_queries_scale_with_unique_ids(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        IncidentRecord.__table__.create(engine)
        factory = sessionmaker(bind=engine)
        with factory.begin() as session:
            for key in ("A", "B", "unrelated"):
                session.add(IncidentRecord(id=key, payload={"id": key}, opened_at=1, updated_at=1))

        queries = []

        @event.listens_for(engine, "before_cursor_execute")
        def record(conn, cursor, statement, parameters, context, executemany):
            queries.append((statement, parameters))

        # Run the SQL lookup against SQLite and isolate validation from write queries.
        with (
            patch.object(incidents, "_is_postgres", return_value=True),
            patch.object(incidents, "get_session", factory),
            patch.object(incidents, "sync_queue_items", return_value={"results": []}),
        ):
            for keys, expected in [
                ([], 0), (["A"], 1), (["A", "B"] * 100, 1),
                ([str(i) for i in range(501)], 2),
            ]:
                with self.subTest(size=len(keys)):
                    queries.clear()
                    items = [CREATE] + [update(key, i) for i, key in enumerate(keys)]
                    sync_batch(SyncBatchRequest(items=items), ADMIN)
                    self.assertEqual(len(queries), expected)
                    self.assertCountEqual([p for _, params in queries for p in params], set(keys))
                    for sql, _ in queries:
                        self.assertIn("incidents.id IN", sql)
                        self.assertNotIn("staffing", sql.lower())
            found = incidents.get_incidents_by_id({"B", "missing"})
            self.assertEqual(set(found), {"B"})
            self.assertEqual(found["B"]["id"], "B")
            self.assertEqual(found["B"]["lifecycle_state"], "open")
            self.assertEqual(found["B"]["lifecycle_history"], [])
            self.assertEqual(found["B"]["notes"], [])
            self.assertEqual(found["B"]["version"], 1)

    def test_scope_and_per_item_force_checks(self):
        officer = Principal(role="officer", subject="field", case_ids=frozenset({"A"}))
        records = {key: {"id": key, "region": "West Zone"} for key in ("A", "B")}
        items = [update("A", 0), update("B", 1), dict(update("A", 2), force=True)]
        with (
            patch.object(incidents, "_is_postgres", return_value=False),
            patch.object(incidents, "_incidents", records),
            patch.object(incidents, "sync_queue_items", return_value={"results": []}) as apply,
        ):
            sync_batch(SyncBatchRequest(items=items), officer)
            validated = apply.call_args.args[0]
            self.assertEqual([item["incident_id"] for item in validated], ["A", "UNAUTHORIZED", "UNAUTHORIZED"])

    def test_invalid_update_is_rejected_before_writes(self):
        with patch.object(incidents, "sync_queue_items") as apply:
            with self.assertRaises(HTTPException) as error:
                sync_batch(SyncBatchRequest(items=[CREATE, dict(update("A", 0), changes=None)]), ADMIN)
            self.assertEqual(error.exception.status_code, 400)
            apply.assert_not_called()

    def test_draft_remapping_repeated_edits_missing_id_and_replay(self):
        with patch.dict(os.environ, PERSISTENCE_BACKEND="memory"):
            incidents.reset()
            try:
                batch = SyncBatchRequest(items=[
                    CREATE, update("draft", 0), update("draft", 1, 2),
                    update("draft", 2, 1), update("missing", 3),
                ])
                result = sync_batch(batch, ADMIN)
                self.assertEqual([r["status"] for r in result["results"]],
                                 ["applied", "applied", "applied", "conflict", "failed"])
                replay = sync_batch(batch, ADMIN)
                self.assertEqual(replay["replayed_count"], 3)
                self.assertTrue(replay["results"][3]["replayed"])
                self.assertEqual(replay["results"][3]["status"], "conflict")
                self.assertEqual(replay["results"][4]["status"], "failed")
                self.assertEqual(len(incidents._incidents), 1)
            finally:
                incidents.reset()
