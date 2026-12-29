from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.services.csv_mule_scorer import StatementParseError, score_rapid_passthrough_csv
from app.services.passthrough_detector import analyze_statement_csv

router = APIRouter(prefix="/api/statement-scanner", tags=["Statement CSV Mule Scanner"])


class StatementScanRequest(BaseModel):
    csv_text: str = Field(..., min_length=10, max_length=250000)
    dwell_threshold_minutes: float = Field(default=15.0, ge=1.0, le=180.0)
    structuring_threshold_inr: float = Field(default=50000.0, ge=5000.0, le=1000000.0)


class PassthroughScoreRequest(BaseModel):
    csv_text: str = Field(..., min_length=1, max_length=250000)
    window_minutes: float = Field(default=15.0, gt=0.0, le=180.0)
    passthrough_ratio_threshold: float = Field(default=0.80, gt=0.0, le=1.0)


@router.post("/scan")
def scan_statement_csv_endpoint(body: StatementScanRequest):
    try:
        return analyze_statement_csv(
            csv_text=body.csv_text,
            dwell_threshold_minutes=body.dwell_threshold_minutes,
            structuring_threshold_inr=body.structuring_threshold_inr,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/analyze-passthrough")
def analyze_passthrough_csv_endpoint(body: PassthroughScoreRequest):
    """Parse bank statement CSV deterministically and score rapid-passthrough mule patterns."""
    try:
        return score_rapid_passthrough_csv(
            body.csv_text,
            window_minutes=body.window_minutes,
            passthrough_ratio_threshold=body.passthrough_ratio_threshold,
        )
    except StatementParseError as exc:
        return JSONResponse(
            status_code=422,
            content={"code": "csv_parse_error", "detail": str(exc), "errors": exc.errors},
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc