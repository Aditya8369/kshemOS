from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.benchmark_runner import (
    BENCHMARK_TEST_SUITE,
    run_scam_rule_benchmark,
    run_threshold_sweep,
)

router = APIRouter(prefix="/api/benchmark", tags=["Rule Regression Benchmarker"])


class CustomBenchmarkCase(BaseModel):
    case_id: str | None = Field(default=None, max_length=40)
    category: str = Field(default="custom", max_length=60)
    expected_is_scam: bool = Field(default=True)
    transcript: str = Field(..., min_length=5, max_length=3000)


class BenchmarkRunRequest(BaseModel):
    threshold: int = Field(default=50, ge=1, le=99)
    custom_cases: list[CustomBenchmarkCase] = Field(default_factory=list, max_length=50)


class ThresholdSweepRequest(BaseModel):
    min_threshold: int = Field(default=30, ge=1, le=99)
    max_threshold: int = Field(default=90, ge=1, le=99)
    step: int = Field(default=5, ge=1, le=50)
    baseline_f1: float | None = Field(default=None, ge=0.0, le=1.0)
    dataset: str = Field(default="labeled")
    include_inconclusive: bool = Field(default=False)
    fail_on_regression: bool = Field(default=False)
    custom_cases: list[CustomBenchmarkCase] = Field(default_factory=list, max_length=50)


@router.get("/suite")
def get_benchmark_suite():
    return {
        "total": len(BENCHMARK_TEST_SUITE),
        "cases": BENCHMARK_TEST_SUITE,
    }


@router.get("/run")
def run_default_benchmark(threshold: int = Query(default=50, ge=1, le=99)):
    return run_scam_rule_benchmark(threshold=threshold)


@router.post("/run")
def run_custom_benchmark(body: BenchmarkRunRequest):
    return run_scam_rule_benchmark(
        threshold=body.threshold,
        custom_cases=[c.model_dump() for c in body.custom_cases],
    )


@router.get("/sweep")
def get_threshold_sweep(
    min_threshold: int = Query(default=30, ge=1, le=99),
    max_threshold: int = Query(default=90, ge=1, le=99),
    step: int = Query(default=5, ge=1, le=50),
    baseline_f1: float | None = Query(default=None, ge=0.0, le=1.0),
    dataset: str = Query(default="labeled"),
    include_inconclusive: bool = Query(default=False),
    fail_on_regression: bool = Query(default=False),
) -> JSONResponse:
    try:
        report = run_threshold_sweep(
            min_threshold=min_threshold,
            max_threshold=max_threshold,
            step=step,
            baseline_f1=baseline_f1,
            dataset=dataset,
            include_inconclusive=include_inconclusive,
        )
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    status_code = 409 if (fail_on_regression and report["regression_guard"]["regression_detected"]) else 200
    return JSONResponse(status_code=status_code, content=report)


@router.post("/sweep")
def post_threshold_sweep(body: ThresholdSweepRequest) -> JSONResponse:
    try:
        report = run_threshold_sweep(
            min_threshold=body.min_threshold,
            max_threshold=body.max_threshold,
            step=body.step,
            baseline_f1=body.baseline_f1,
            dataset=body.dataset,
            include_inconclusive=body.include_inconclusive,
            custom_cases=[c.model_dump() for c in body.custom_cases],
        )
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    status_code = 409 if (body.fail_on_regression and report["regression_guard"]["regression_detected"]) else 200
    return JSONResponse(status_code=status_code, content=report)