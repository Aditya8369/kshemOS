"""
FastAPI Router for Digital Arrest Video Call Stage & Uniform Artifact Inspector.
"""

from typing import List, Optional
from fastapi import APIRouter, HTTPException, Query

from app.models import (
    StageUniformInspectionRequest,
    StageUniformInspectionResponse,
    UniformRegulationRecord,
    StageInspectionStatsResponse,
    VideoForensicAnalysisRequest,
    VideoForensicAnalysisResponse,
)
from app.services.stage_uniform_inspector import (
    default_stage_inspector_service,
)
from app.services.video_forensics import (
    default_video_forensics_service,
)

router = APIRouter(prefix="/api/stage-inspector", tags=["Stage & Uniform Inspector"])


@router.post("/inspect", response_model=StageUniformInspectionResponse)
def inspect_video_call_stage(request: StageUniformInspectionRequest):
    """
    Analyzes an uploaded video call screenshot for synthetic background blur bleeding,
    virtual chroma fringes, perspective warps, and uniform rank insignia violations.
    Automatically preserves the original image and EXIF metadata in the Evidence Vault.
    """
    return default_stage_inspector_service.inspect_stage(request)


@router.get("/regulations", response_model=List[UniformRegulationRecord])
def get_uniform_regulations():
    """Returns official Indian police and federal agency uniform regulation standards."""
    return default_stage_inspector_service.get_regulations()


@router.get("/inspections", response_model=List[StageUniformInspectionResponse])
def list_inspections():
    """Lists recent video call stage inspections with forensic verdicts."""
    return default_stage_inspector_service.list_inspections()


@router.get("/inspections/{inspection_id}", response_model=StageUniformInspectionResponse)
def get_inspection_detail(inspection_id: str):
    """Retrieves full visual forensic inspection report and vaulted evidence pointers."""
    res = default_stage_inspector_service.get_inspection(inspection_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"Inspection '{inspection_id}' not found")
    return res


@router.get("/stats", response_model=StageInspectionStatsResponse)
def get_inspection_statistics():
    """Returns aggregate visual stage forgery statistics and Evidence Vault counts."""
    return default_stage_inspector_service.get_stats()


# -----------------------------------------------------------------------------
# AI Digital Arrest Video Call Interceptor & Watermark Forensics Endpoints
# -----------------------------------------------------------------------------

@router.post("/video/analyze", response_model=VideoForensicAnalysisResponse)
def analyze_video_call_stream(request: VideoForensicAnalysisRequest):
    """
    Samples video call stream at 5 FPS and inspects facial landmark gaze-vs-pose divergence,
    collar seam spectral boundary discontinuities, and cross-references authoritative police crests.
    Preserves forensic exhibit in the Evidence Vault under Section 35/105 BNSS 2023.
    """
    return default_video_forensics_service.analyze_video_call(request)


@router.get("/video/inspections", response_model=List[VideoForensicAnalysisResponse])
def list_video_inspections():
    """Lists recent frame-by-frame digital arrest video call forensics analyses."""
    return default_video_forensics_service.list_analyses()


@router.get("/video/inspections/{analysis_id}", response_model=VideoForensicAnalysisResponse)
def get_video_inspection(analysis_id: str):
    """Retrieves full frame-by-frame anomaly telemetry for a video call inspection."""
    res = default_video_forensics_service.get_analysis(analysis_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"Video analysis '{analysis_id}' not found")
    return res


@router.get("/video/report/{analysis_id}")
def get_video_forensic_report(analysis_id: str):
    """Exports formal Section 63 BSA Digital Arrest Forensic Examination Certificate."""
    res = default_video_forensics_service.get_analysis(analysis_id)
    if not res:
        raise HTTPException(status_code=404, detail=f"Video analysis '{analysis_id}' not found")
    return {
        "analysis_id": analysis_id,
        "video_sha256": res.video_sha256,
        "forensic_report_markdown": res.forensic_report_markdown,
        "risk_verdict": res.risk_verdict,
        "synthetic_probability": res.overall_synthetic_probability,
    }


