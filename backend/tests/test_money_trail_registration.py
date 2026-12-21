"""Registration and end-to-end contracts for both Money Trail route families."""

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import app
from app.routers.money_trail import money_router
from app.security import Principal, get_current_principal
from app.services import money_trail_service as service
from app.services.persistence import reset_engine_cache


def registered_routes(router):
    for route in router.routes:
        # FastAPI versions either flatten included routers or retain the original.
        nested = getattr(route, "original_router", None)
        if nested is not None:
            yield from registered_routes(nested)
        elif getattr(route, "path", "").startswith(("/api/trail/", "/api/money-trail/")):
            for method in route.methods:
                yield method, route.path


class MoneyTrailRegistrationTests(unittest.TestCase):
    def test_each_public_route_is_registered_once(self):
        expected = [
            ("GET", "/api/trail/accounts"),
            ("GET", "/api/trail/trace/{source_account}"),
            ("GET", "/api/money-trail/analysis"),
            ("POST", "/api/money-trail/ingest"),
            ("GET", "/api/money-trail/section-102-schedule"),
            ("GET", "/api/money-trail/sample-csv"),
            ("GET", "/api/money-trail/nodal-directory"),
            ("POST", "/api/money-trail/preview-notice"),
            ("POST", "/api/money-trail/generate-notice-pdf"),
            ("GET", "/api/money-trail/cluster-analysis"),
            ("GET", "/api/money-trail/pmla-str"),
            ("POST", "/api/money-trail/pmla-str/export"),
        ]
        self.assertCountEqual(registered_routes(app), expected)


class MoneyTrailIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DATABASE_URL=f"sqlite:///{Path(tmp.name) / 'cases.db'}")
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(reset_engine_cache)
        api = FastAPI()
        api.include_router(money_router)
        api.dependency_overrides[get_current_principal] = lambda: Principal(
            role="officer", subject="investigator", case_ids=frozenset({"A", "B"})
        )
        self.client = TestClient(api, base_url="http://testserver/api/money-trail/")
        self.addCleanup(self.client.close)

    def test_csv_and_json_share_case_analysis(self):
        sample = self.client.get("sample-csv").json()["csv_data"]
        csv = self.client.post("ingest", json={"case_id": "A", "raw_csv": sample})
        self.assertEqual(csv.status_code, 200, csv.text)
        for fmt in ("JSON", "CFCFRMS_JSON"):
            with self.subTest(fmt=fmt):
                result = self.client.post("ingest", json={
                    "case_id": "B", "format": fmt, "transactions": service.DEFAULT_TRANSACTIONS,
                })
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["edges"], csv.json()["edges"])
        for case in ("A", "B"):
            analysis = self.client.get("analysis", params={"case_id": case}).json()
            self.assertEqual(analysis["case_id"], case)
            self.assertEqual(analysis["edges"], csv.json()["edges"])

    def test_invalid_inputs_do_not_create_sample_cases(self):
        for data in (
            {"raw_csv": "sender,receiver,amount\na,b,10"},
            {"raw_csv": "utr,timestamp,sender,receiver,amount\n1,bad,a,b,10"},
            {"format": "JSON", "transactions": []},
            {"format": "CSV", "transactions": service.DEFAULT_TRANSACTIONS},
            {"format": "UNKNOWN", "transactions": service.DEFAULT_TRANSACTIONS},
        ):
            with self.subTest(fmt=data.get("format")):
                response = self.client.post("ingest", json={"case_id": "A", **data})
                self.assertEqual(response.status_code, 422)
        self.assertEqual(self.client.get("analysis?case_id=A").status_code, 404)

    def test_cluster_analysis_reuses_reconstruction(self):
        rows = service.DEFAULT_TRANSACTIONS[:2]
        response = self.client.post("ingest", json={"case_id": "A", "transactions": rows})
        self.assertEqual(response.status_code, 200)
        with patch.object(service, "analyze_money_laundering_network",
                          wraps=service.analyze_money_laundering_network) as graph:
            result = self.client.get("cluster-analysis?case_id=A")
        self.assertEqual(result.status_code, 200, result.text)
        graph.assert_called_once()
        self.assertEqual(graph.call_args.kwargs["case_id"], "A")
        self.assertEqual(len(graph.call_args.kwargs["transaction_records"]), len(rows))

    def test_notices_and_reports_use_the_imported_case(self):
        rows = [dict(row, utr_number="CUSTOM-" + row["utr_number"])
                for row in service.DEFAULT_TRANSACTIONS]
        result = self.client.post("ingest", json={"case_id": "A", "transactions": rows})
        self.assertEqual(result.status_code, 200)
        payload = {"case_id": "A", "account_ids": ["ACC-HUB-MULE-CENTRAL"]}
        preview = self.client.post("preview-notice", json=payload)
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(len(preview.json()["accounts"]), 1)
        self.assertIn("CUSTOM-", preview.text)
        pdf = self.client.post("generate-notice-pdf", json=payload)
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))
        for report in (
            self.client.get("pmla-str?case_id=A"),
            self.client.post("pmla-str/export", json={"case_id": "A", "export_format": "XML"}),
        ):
            self.assertEqual(report.status_code, 200, report.text)
            self.assertEqual(report.json()["case_id"], "A")
            transactions = report.json()["suspicious_transactions"]
            self.assertTrue(transactions)
            self.assertTrue(all(row["utr_number"].startswith("CUSTOM-") for row in transactions))
