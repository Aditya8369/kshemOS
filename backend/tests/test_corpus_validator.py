from copy import deepcopy

from app.data.labeled_scam_benchmark import BENCHMARK_CASES
from app.services.corpus_validator import validate_corpus


def valid_record(**overrides):
    record = {
        "id": "TEST-001",
        "category": "digital_arrest",
        "ground_truth_band": "critical",
        "transcript": "This is a synthetic scam message.",
    }
    record.update(overrides)
    return record


def test_existing_benchmark_is_valid():
    result = validate_corpus()
    assert result["total_entries"] == len(BENCHMARK_CASES)
    assert result["valid"] is True
    assert result["error_count"] == 0


def test_detects_exact_duplicate_transcripts():
    result = validate_corpus([
        valid_record(),
        valid_record(id="TEST-002"),
    ])
    assert result["duplicate_count"] == 1
    assert any(error["field"] == "transcript" for error in result["errors"])


def test_detects_missing_required_fields():
    result = validate_corpus([{"id": "TEST-003"}])
    missing = {error["field"] for error in result["errors"]}
    assert {"category", "ground_truth_band", "transcript"} <= missing


def test_detects_invalid_category():
    result = validate_corpus([valid_record(category="unknown_scam")])
    assert any(error["field"] == "category" for error in result["errors"])


def test_detects_invalid_risk_classification():
    result = validate_corpus([valid_record(ground_truth_band="extreme")])
    assert any(error["field"] == "ground_truth_band" for error in result["errors"])


def test_detects_empty_transcript():
    result = validate_corpus([valid_record(transcript="   ")])
    assert any(error["field"] == "transcript" for error in result["errors"])


def test_does_not_mutate_original_corpus():
    original = deepcopy(BENCHMARK_CASES)
    validate_corpus(BENCHMARK_CASES)
    assert BENCHMARK_CASES == original


def test_returns_validation_summary():
    result = validate_corpus([valid_record()])
    assert result["valid"] is True
    assert result["total_entries"] == 1
    assert result["valid_entries"] == 1
    assert result["invalid_entries"] == 0
    assert result["errors"] == []
