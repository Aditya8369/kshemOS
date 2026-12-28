from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.passthrough_detector import analyze_statement_csv

router = APIRouter(prefix="/api/statement-scanner", tags=["Statement CSV Mule Scanner"])


class StatementScanRequest(BaseModel):
    csv_text: str = Field(..., min_length=10, max_length=250000)
    dwell_threshold_minutes: float = Field(default=15.0, ge=1.0, le=180.0)
    structuring_threshold_inr: float = Field(default=50000.0, ge=5000.0, le=1000000.0)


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