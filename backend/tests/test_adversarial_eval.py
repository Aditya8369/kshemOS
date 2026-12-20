import io

import pytest
from PIL import Image

from app.services.adversarial_eval import (
    EvaluationCaseRegistry,
    calculate_metrics,
    run_evaluation,
    transform_text,
    transform_url,
    transform_image,
    transform_audio,
    EvaluationCancelled,
)


def test_text_transformations_are_deterministic():
    sample = "Verify your account immediately"
    assert transform_text(sample, "whitespace") == "Verify \tyour \taccount \timmediately"
    assert transform_text(sample, "unicode_confusables") != sample
    assert transform_text(sample, "segmentation") == (
        "Ver ify  yo ur  acc oun t i mme dia tel y"
    )


def test_url_transformations_do_not_fetch_remote_content():
    sample = "https://example.com/login"
    assert transform_url(sample, "mixed_case") != sample
    assert "evaluation.invalid" in transform_url(sample, "redirect_wrapper")
    assert "%2F" in transform_url(sample, "encoded_path")


def test_unsupported_transform_is_rejected():
    with pytest.raises(ValueError):
        transform_text("sample", "execute_script")


def test_case_requires_independent_review():
    registry = EvaluationCaseRegistry()
    case = registry.add("text", "sample scam", True, "synthetic", "author")

    with pytest.raises(ValueError, match="Independent"):
        registry.review(case["id"], "author", True)

    accepted = registry.review(case["id"], "reviewer", True)
    assert accepted["status"] == "accepted"
    assert len(registry.accepted_cases()) == 1


def test_accepted_labels_cannot_be_changed_by_review():
    registry = EvaluationCaseRegistry()
    case = registry.add("text", "sample", True, "synthetic", "author")
    registry.review(case["id"], "reviewer", True)

    with pytest.raises(ValueError, match="already"):
        registry.review(case["id"], "another-reviewer", False)


def test_metrics_calculate_precision_recall_and_errors():
    metrics = calculate_metrics([
        {"expected": True, "predicted": True},
        {"expected": True, "predicted": False},
        {"expected": False, "predicted": True},
        {"expected": False, "predicted": False},
    ])
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["false_positive_rate"] == 0.5
    assert metrics["false_negative_rate"] == 0.5


def test_evaluation_uses_only_accepted_cases_and_produces_hash():
    registry = EvaluationCaseRegistry()
    pending = registry.add("text", "pending case", True, "synthetic", "author")
    accepted = registry.add("text", "accepted scam", True, "synthetic", "author")
    registry.review(accepted["id"], "reviewer", True)

    calls = []

    def detector(modality, sample):
        calls.append((modality, sample))
        return True

    report = run_evaluation(
        registry.accepted_cases(),
        detector,
        detector_version="detector-v1",
        ruleset_version="rules-v1",
        model_version="model-v1",
    )

    assert len(calls) == 3
    assert report["overall"]["total"] == 3
    assert report["report_sha256"]
    assert report["detector_version"] == "detector-v1"
    assert pending["id"] not in str(report)


def test_evaluation_requires_pinned_versions():
    with pytest.raises(ValueError, match="Pinned"):
        run_evaluation(
            [], lambda modality, sample: False,
            detector_version="", ruleset_version="r1", model_version="m1"
        )


def test_image_transform_is_safe_and_bounded():
    output = io.BytesIO()
    Image.new("RGB", (32, 32), "white").save(output, format="PNG")
    transformed = transform_image(output.getvalue(), "resize")
    assert transformed.startswith(b"\x89PNG")



def test_evaluation_coverage_includes_failed_transformations():
    registry = EvaluationCaseRegistry()
    case = registry.add("text", "coverage sample", True, "synthetic", "author")
    registry.review(case["id"], "reviewer", True)

    calls = {"count": 0}

    def detector(modality, sample):
        calls["count"] += 1
        if calls["count"] == 2:
            raise RuntimeError("simulated detector failure")
        return True

    report = run_evaluation(
        registry.accepted_cases(),
        detector,
        detector_version="d1",
        ruleset_version="r1",
        model_version="m1",
    )

    assert report["overall"]["attempted"] == 3
    assert report["overall"]["total"] == 2
    assert report["overall"]["coverage"] == pytest.approx(2 / 3)


def test_evaluation_enforces_case_limit():
    cases = [
        {"status": "accepted", "modality": "text", "sample": "one",
         "id": "1", "expected_label": True, "sample_sha256": "abc"},
        {"status": "accepted", "modality": "text", "sample": "two",
         "id": "2", "expected_label": True, "sample_sha256": "def"},
    ]

    with pytest.raises(ValueError, match="case limit"):
        run_evaluation(
            cases, lambda modality, sample: True,
            detector_version="d1", ruleset_version="r1", model_version="m1",
            max_cases=1,
        )


def test_evaluation_supports_cancellation():
    cases = [
        {"status": "accepted", "modality": "text", "sample": "sample",
         "id": "1", "expected_label": True, "sample_sha256": "abc"},
    ]

    with pytest.raises(EvaluationCancelled):
        run_evaluation(
            cases, lambda modality, sample: True,
            detector_version="d1", ruleset_version="r1", model_version="m1",
            cancel_check=lambda: True,
        )


def test_audio_segment_boundary_adds_deterministic_silence():
    import numpy as np
    from scipy.io import wavfile

    output = io.BytesIO()
    wavfile.write(output, 16000, np.ones(1600, dtype=np.int16))

    original = output.getvalue()
    first = transform_audio(original, "segment_boundary")
    second = transform_audio(original, "segment_boundary")

    assert first == second
    assert len(first) > len(original)



def test_accepted_case_snapshots_cannot_mutate_registry_labels():
    registry = EvaluationCaseRegistry()
    case = registry.add("text", "sample", True, "synthetic", "author")
    registry.review(case["id"], "reviewer", True)

    snapshot = registry.accepted_cases()
    snapshot[0]["expected_label"] = False
    snapshot[0]["status"] = "rejected"

    accepted = registry.accepted_cases()
    assert accepted[0]["expected_label"] is True
    assert accepted[0]["status"] == "accepted"


def test_zero_successful_results_still_report_modality_coverage():
    registry = EvaluationCaseRegistry()
    case = registry.add("text", "sample", True, "synthetic", "author")
    registry.review(case["id"], "reviewer", True)

    def failing_detector(modality, sample):
        raise RuntimeError("detector unavailable")

    report = run_evaluation(
        registry.accepted_cases(),
        failing_detector,
        detector_version="d1",
        ruleset_version="r1",
        model_version="m1",
    )

    assert report["by_modality"]["text"]["total"] == 0
    assert report["by_modality"]["text"]["attempted"] == 3
    assert report["by_modality"]["text"]["coverage"] == 0.0
