import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event

from app.routers.money_trail import money_router
from app.security import Principal, get_current_principal
from app.services.persistence import get_engine, reset_engine_cache

CSV = "utr_number,timestamp_iso,sender_account,receiver_account,amount\nT1,2026-01-01T00:00:00Z,A,B,125"
ROW = dict(utr_number="T2", timestamp_iso="2026-01-01T00:00:00Z", sender_account="A",
           receiver_account="B", sender_bank="SBI", receiver_bank="Axis", amount=210)


class MoneyTrailPersistenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DATABASE_URL=f"sqlite:///{Path(tmp.name) / 'trail.db'}")
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(reset_engine_cache)
        self.app = FastAPI()
        self.app.include_router(money_router)
        self.actor = Principal(role="officer", subject="one", case_ids=frozenset({"A", "B"}))
        self.app.dependency_overrides[get_current_principal] = lambda: self.actor
        self.client = TestClient(self.app, base_url="http://testserver/api/money-trail/")
        self.addCleanup(self.client.close)

    def ingest(self, case="A", **data):
        return self.client.post("ingest", json={"case_id": case, **(data or {"raw_csv": CSV})})

    def read(self, case="A"):
        return self.client.get("analysis", params={"case_id": case})

    def test_restart_and_second_process(self):
        response = self.ingest()
        self.assertEqual(response.status_code, 200, response.text)
        reset_engine_cache()
        self.assertEqual(self.read().json()["total_volume_inr"], 125)
        subprocess.run([sys.executable, "-c",
                        "from app.services.money_trail_store import load_transactions; "
                        "assert load_transactions('A')[0].amount == 125"],
                       cwd=Path(__file__).resolve().parents[1], check=True, timeout=60)

    def test_replacement_and_case_isolation(self):
        self.assertEqual(self.ingest().status_code, 200)
        self.assertEqual(self.read("B").status_code, 404)
        self.assertEqual(self.ingest("B").status_code, 200)
        self.assertEqual(self.ingest(format="JSON", transactions=[ROW]).status_code, 200)
        self.assertEqual(self.read().json()["total_volume_inr"], 210)
        self.assertEqual(self.read("B").json()["total_volume_inr"], 125)
        schedule = self.client.get("section-102-schedule?case_id=A")
        self.assertEqual(schedule.status_code, 200)
        expected = self.read().json()["section_102_schedule"]
        for field in ("case_id", "items", "total_resting_amount_inr", "total_dispersed_amount_inr"):
            self.assertEqual(schedule.json()[field], expected[field])

    def test_invalid_replacements_preserve_previous_snapshot(self):
        self.assertEqual(self.ingest().status_code, 200)
        for data in ({"raw_csv": CSV + "\nshort,row"}, {"raw_csv": CSV + "\nT2,date,B,C,nan"},
                     {"transactions": []}, {"format": "CSV", "transactions": [ROW]},
                     {"transactions": [ROW, dict(ROW, amount=-1)]}):
            with self.subTest(data=data):
                self.assertEqual(self.ingest(**data).status_code, 422)
                self.assertEqual(self.read().json()["total_volume_inr"], 125)

    def test_database_error_rolls_back(self):
        self.assertEqual(self.ingest().status_code, 200)
        engine = get_engine()

        def fail_after_write(conn, cursor, statement, *args):
            if statement.startswith("INSERT INTO money_trail_cases"):
                raise RuntimeError("failure after write")

        event.listen(engine, "after_cursor_execute", fail_after_write)
        try:
            with self.assertRaisesRegex(RuntimeError, "failure after write"):
                self.ingest(transactions=[ROW])
        finally:
            event.remove(engine, "after_cursor_execute", fail_after_write)
        self.assertEqual(self.read().json()["total_volume_inr"], 125)

    def test_scope_is_checked_before_reads_writes_and_exports(self):
        self.assertEqual(self.ingest().status_code, 200)
        self.actor = Principal(role="officer", subject="two", case_ids=frozenset({"B"}))
        for path in ("analysis", "cluster-analysis", "section-102-schedule", "pmla-str"):
            self.assertEqual(self.client.get(path, params={"case_id": "A"}).status_code, 404)
        self.assertEqual(self.ingest(transactions=[ROW]).status_code, 404)
        self.assertEqual(self.client.post("pmla-str/export", json={"case_id": "A"}).status_code, 404)
        self.actor = Principal(role="citizen", case_ids=frozenset({"A"}))
        self.assertEqual(self.read().status_code, 403)
        self.app.dependency_overrides.clear()
        self.assertEqual(self.read().status_code, 401)
