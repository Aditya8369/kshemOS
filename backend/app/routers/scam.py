from typing import Any, Dict, Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models import (
    ScamAnalyzeRequest,
    ScamAnalyzeResponse,
    ModelConfigUpdateRequest,
    ModelRollbackRequest,
    BenchmarkEvaluationResponse,
)
from app.services.scam_detection import (
    analyze_transcript,
    get_model_config,
    update_model_config,
    rollback_model,
    evaluate_benchmark,
)
from app.services.scam_streaming import default_streaming_scorer

router = APIRouter(prefix="/api/scam", tags=["Digital Arrest Agent"])


@router.post("/analyze", response_model=ScamAnalyzeResponse)
def analyze(payload: ScamAnalyzeRequest):
    result = analyze_transcript(
        transcript=payload.transcript,
        caller_claims_to_be=payload.caller_claims_to_be,
        model_version=payload.model_version,
        context=payload.context,
    )
    return result


@router.get("/models")
def get_models():
    """Retrieve active risk model configuration, available versions, and thresholds."""
    return get_model_config()


@router.post("/models/config")
def update_configuration(payload: ModelConfigUpdateRequest):
    """Update active model version, detection thresholds, or fallback behavior."""
    try:
        thresh = (payload.thresholds.model_dump(exclude_unset=True, exclude_none=True) if payload.thresholds else None)
        return update_model_config(
            active_version=payload.active_version,
            thresholds=thresh,
            fallback_enabled=payload.fallback_enabled,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.post("/models/rollback")
def rollback(payload: ModelRollbackRequest):
    """Roll back active model version to baseline or designated target version."""
    try:
        return rollback_model(
            target_version=payload.target_version,
            reason=payload.reason,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err))


@router.post("/benchmark", response_model=BenchmarkEvaluationResponse)
def run_benchmark(payload: Optional[Dict[str, Any]] = None):
    """Run full evaluation against labeled scam & benign benchmark cases."""
    version = payload.get("model_version") if payload else None
    return evaluate_benchmark(model_version=version)


class StreamInitRequest(BaseModel):
    window_size: int = Field(default=50, ge=1, le=500)
    overlap: int = Field(default=10, ge=0, le=499)
    caller_claims_to_be: Optional[str] = None
    model_version: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class StreamChunkRequest(BaseModel):
    chunk: str = Field(..., max_length=20000)
    finalize: bool = False


@router.post("/stream/{session_id}/init")
def init_stream_session(session_id: str, payload: StreamInitRequest = StreamInitRequest()):
    """Initialize a session-scoped sliding-window scam scoring session."""
    try:
        return default_streaming_scorer.create_session(
            session_id=session_id,
            window_size=payload.window_size,
            overlap=payload.overlap,
            caller_claims_to_be=payload.caller_claims_to_be,
            model_version=payload.model_version,
            context=payload.context,
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@router.post("/stream/{session_id}/chunk")
def submit_stream_chunk(session_id: str, payload: StreamChunkRequest):
    """Submit a transcript chunk to an active streaming scoring session."""
    try:
        return default_streaming_scorer.submit_chunk(
            session_id=session_id,
            chunk=payload.chunk,
            finalize=payload.finalize,
        )
    except KeyError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except RuntimeError as err:
        raise HTTPException(status_code=409, detail=str(err)) from err


@router.get("/stream/{session_id}/status")
def get_stream_status(session_id: str):
    """Retrieve current cumulative risk and flagged phrases for a streaming session."""
    try:
        return default_streaming_scorer.get_status(session_id)
    except KeyError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err


@router.post("/stream/{session_id}/finalize")
def finalize_stream_session(session_id: str):
    """Flush remaining buffered tokens and finalize a streaming session."""
    try:
        return default_streaming_scorer.finalize_session(session_id)
    except KeyError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err
    except RuntimeError as err:
        raise HTTPException(status_code=409, detail=str(err)) from err


@router.delete("/stream/{session_id}")
def delete_stream_session(session_id: str):
    """Explicitly clean up a streaming session."""
    default_streaming_scorer.delete_session(session_id)
    return {"session_id": session_id, "deleted": True}
