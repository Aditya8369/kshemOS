"""Unit and API tests for calibrated threshold sweep & PR evaluation (#959)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.data.labeled_scam_benchmark import get_binary_labeled_cases
from app.routers import rule_benchmark
from app.services.benchmark_runner import (
    compute_classification_metrics,
    run_threshold_sweep,
)


def test_compute_classification_metrics_synthetic_matrices():
    m = compute_classification_metrics(tp=8, fp=2, tn=6, fn=4)
    assert m["precision"] == 0.8
    assert m["recall"] == round(8 / 12, 4)
    assert m["false_positive_rate"] == 0.25
    assert m["specificity"] == 0.75
    assert m["accuracy"] == 0.7
    expected_f1 = (2 * 0.8 * (8 / 12)) / (0.8 + (8 / 12))
    assert m["f1_score"] == round(expected_f1, 4)


def test_compute_classification_metrics_zero_division_safety():
    empty = compute_classification_metrics(tp=0, fp=0, tn=0, fn=0)
    assert empty == {
        "precision": 0.0,
        "recall": 0.0,
        "f1_score": 0.0,
        "false_positive_rate": 0.0,
        "specificity": 0.0,
        "accuracy": 0.0,
    }

    no_negatives = compute_classification_metrics(tp=5, fp=0, tn=0, fn=0)
    assert no_negatives["precision"] == 1.0
    assert no_negatives["recall"] == 1.0
    assert no_negatives["f1_score"] == 1.0
    assert no_negatives["false_positive_rate"] == 0.0


def test_get_binary_labeled_cases_excludes_or_includes_inconclusive():
    excl = get_binary_labeled_cases(include_inconclusive=False)
    incl = get_binary_labeled_cases(include_inconclusive=True)
    assert len(incl) > len(excl)
    assert all(c["ground_truth_band"] != "inconclusive" for c in excl)


def test_run_threshold_sweep_validation_and_regression_guard():
    with pytest.raises(ValueError):
        run_threshold_sweep(min_threshold=80, max_threshold=40)
    with pytest.raises(ValueError):
        run_threshold_sweep(step=0)
    with pytest.raises(ValueError):
        run_threshold_sweep(baseline_f1=1.5)
    with pytest.raises(ValueError):
        run_threshold_sweep(dataset="unknown")

    report = run_threshold_sweep(min_threshold=30, max_threshold=90, step=15, baseline_f1=0.1)
    assert report["dataset"] == "labeled"
    assert report["total_cases"] > 0
    assert report["points"][0]["threshold"] == 30
    assert report["points"][-1]["threshold"] == 90
    assert report["regression_guard"]["status"] == "pass"
    assert report["regression_guard"]["regression_detected"] is False

    strict = run_threshold_sweep(min_threshold=30, max_threshold=90, step=15, baseline_f1=1.0)
    if strict["recommended"]["metrics"]["f1_score"] < 1.0:
        assert strict["regression_guard"]["status"] == "fail"
        assert strict["regression_guard"]["regression_detected"] is True


def test_sweep_api_endpoints():
    test_app = FastAPI()
    test_app.include_router(rule_benchmark.router)
    client = TestClient(test_app)

    resp = client.get("/api/benchmark/sweep?min_threshold=30&max_threshold=90&step=20")
    assert resp.status_code == 200
    body = resp.json()
    assert "points" in body and len(body["points"]) >= 4
    assert "recommended" in body
    assert "false_positive_rate" in body["recommended"]["metrics"]

    bad = client.get("/api/benchmark/sweep?min_threshold=80&max_threshold=30")
    assert bad.status_code == 422

    post_resp = client.post(
        "/api/benchmark/sweep",
        json={
            "min_threshold": 40,
            "max_threshold": 80,
            "step": 20,
            "dataset": "combined",
            "baseline_f1": 0.1,
        },
    )
    assert post_resp.status_code == 200
    assert post_resp.json()["dataset"] == "combined"
