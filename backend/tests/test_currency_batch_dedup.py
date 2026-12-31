"""Unit and API tests for currency batch SHA-256 deduplication and forensic manifest."""

from __future__ import annotations

import hashlib
import io
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.routers import currency_batch
from app.routers.currency_batch import router as currency_batch_router, scan_currency_batch


def _make_png_bytes(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (32, 32), color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_batch_dedup_five_image_critical_scenario():
    img_a = _make_png_bytes((255, 0, 0))
    img_b = _make_png_bytes((0, 255, 0))
    img_c = _make_png_bytes((0, 0, 255))

    calls: list[str] = []

    def _mock_scanner(data: bytes) -> dict:
        digest = hashlib.sha256(data).hexdigest()
        calls.append(digest)
        return {"verdict": "genuine_likely", "confidence": 0.91}

    uploads = [
        ("note_1.png", img_a),
        ("note_2.png", img_b),
        ("note_3_copy.png", img_a),
        ("note_4.png", img_c),
        ("note_5_copy.png", img_b),
    ]
    res = scan_currency_batch(uploads, scanner_fn=_mock_scanner)
    manifest = res["forensic_manifest"]
    summary = manifest["summary"]

    assert summary["total_uploads"] == 5
    assert summary["unique_images"] == 3
    assert summary["duplicate_images"] == 2
    assert summary["scanner_invocations"] == 3
    assert summary["scanned_images"] == 3
    assert summary["failed_images"] == 0
    assert len(calls) == 3

    items = manifest["items"]
    assert items[2]["duplicate"] is True
    assert items[2]["duplicate_of"] == 0
    assert items[2]["status"] == "duplicate"
    assert items[2]["verdict"] == "genuine_likely"

    assert items[4]["duplicate"] is True
    assert items[4]["duplicate_of"] == 1
    assert items[4]["status"] == "duplicate"


def test_batch_dedup_preserves_scan_failures_and_rejects_empty():
    img_bad = b"not-a-valid-image"

    def _failing_scanner(_data: bytes) -> dict:
        raise ValueError("Invalid image bytes")

    res = scan_currency_batch(
        [("bad1.png", img_bad), ("bad2.png", img_bad), ("empty.png", b"")],
        scanner_fn=_failing_scanner,
    )
    summary = res["forensic_manifest"]["summary"]
    assert summary["total_uploads"] == 3
    assert summary["unique_images"] == 1
    assert summary["duplicate_images"] == 1
    assert summary["scanner_invocations"] == 1
    assert summary["failed_images"] == 2
    assert summary["rejected_images"] == 1
    assert res["results"][1]["duplicate_of"] == 0
    assert res["results"][1]["status"] == "failed"
    assert res["results"][2]["status"] == "rejected"


def test_currency_batch_scan_api_endpoint(monkeypatch):
    img_a = _make_png_bytes((10, 20, 30))
    img_b = _make_png_bytes((40, 50, 60))

    invocations = 0

    def _fake_analyze(data: bytes) -> dict:
        nonlocal invocations
        invocations += 1
        return {"verdict": "suspect", "score": 0.8}

    monkeypatch.setattr(currency_batch, "analyze_currency_image", _fake_analyze)

    app = FastAPI()
    app.include_router(currency_batch_router)
    client = TestClient(app)

    resp = client.post(
        "/api/currency-batch/scan",
        files=[
            ("files", ("a1.png", img_a, "image/png")),
            ("files", ("b1.png", img_b, "image/png")),
            ("files", ("a2.png", img_a, "image/png")),
        ],
    )
    assert resp.status_code == 200
    body = resp.json()
    assert invocations == 2
    assert body["summary"]["total_uploads"] == 3
    assert body["summary"]["unique_images"] == 2
    assert body["summary"]["duplicate_images"] == 1
    assert body["forensic_manifest"]["algorithm"] == "SHA-256"
    assert body["forensic_manifest"]["items"][2]["duplicate_of"] == 0
