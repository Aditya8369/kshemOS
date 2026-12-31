
"""
Counterfeit Currency Agent.

Uses lightweight image heuristics to assess image quality.
These heuristics do NOT establish whether a banknote is genuine or counterfeit.
A validated model can be integrated later.
"""
from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageFilter


MODEL_VERSION = "not-configured"

# Conservative thresholds for photo recapture, never authenticity decisions.
MIN_BRIGHTNESS = 45.0
MAX_BRIGHTNESS = 235.0
MIN_CONTRAST = 25.0
MAX_BORDER_RATIO = 0.35
MAX_OVEREXPOSED_RATIO = 0.12
MAX_UNDEREXPOSED_RATIO = 0.25
MIN_ASPECT_RATIO = 1.25
MAX_ASPECT_RATIO = 3.2
MAX_GRADIENT_ANISOTROPY = 4.0


def _recapture_guidance(checks: dict) -> list[str]:
    advice = []
    if not checks.get("sufficient_resolution", True):
        advice.append("Move closer while keeping the entire note in frame.")
    if not checks.get("lighting_acceptable", True):
        advice.append("Use even, diffuse lighting; avoid shadows and glare.")
    if not checks.get("no_glare_hotspots", True):
        advice.append("Tilt the camera slightly or turn off flash to remove bright glare hotspots.")
    if not checks.get("no_severe_underexposure", True):
        advice.append("Move to a brighter area so dark regions of the note are clearly visible.")
    if not checks.get("sharpness_acceptable", True):
        advice.append("Hold the camera steady and tap to focus before recapturing.")
    if not checks.get("note_fully_visible", True):
        advice.append("Leave a clear margin around all four edges of the note.")
    if not checks.get("aspect_ratio_plausible", True):
        advice.append("Capture the full rectangular banknote without extreme cropping.")
    if not checks.get("skew_acceptable", True):
        advice.append("Hold the camera parallel to the note to avoid perspective skew or directional blur.")
    if not checks.get("edge_detail_available", True) or not checks.get("texture_detail_available", True):
        advice.append("Lay the note flat on a contrasting background to make printed details visible.")
    return advice


def _gradient_anisotropy(gray: np.ndarray) -> float:
    """Measure directional gradient imbalance as a lightweight skew/motion-blur indicator."""
    height, width = gray.shape
    if height < 2 or width < 2:
        return 1.0
    gx_mean = float(np.abs(np.diff(gray.astype(np.float32), axis=1)).mean())
    gy_mean = float(np.abs(np.diff(gray.astype(np.float32), axis=0)).mean())
    low = max(min(gx_mean, gy_mean), 1e-3)
    high = max(gx_mean, gy_mean)
    if high < 1.0:
        return 1.0
    return float(high / low)



def _edge_density(gray: np.ndarray) -> float:
    # Simple Sobel-like gradient magnitude via numpy diff (no OpenCV needed).
    gx = np.diff(gray.astype(np.float32), axis=1)
    gy = np.diff(gray.astype(np.float32), axis=0)
    gx = gx[:-1, :]
    gy = gy[:, :-1]
    magnitude = np.sqrt(gx**2 + gy**2)

    if magnitude.size == 0:
        return 0.0

    threshold = magnitude.mean() + magnitude.std()
    edge_pixels = (magnitude > threshold).sum()
    return float(edge_pixels / magnitude.size)


def _texture_uniformity(gray: np.ndarray) -> float:
    # Basic image texture indicator.
    std = gray.astype(np.float32).std()
    return float(std)


def _sharpness(image: Image.Image) -> float:
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    arr = np.asarray(edges, dtype=np.float32)
    return float(arr.var())


def analyze_currency_image(image_bytes: bytes) -> dict:
    """
    Analyze image quality using lightweight heuristics.

    Authenticity prediction is unavailable until a validated
    currency authentication model is integrated.
    """
    try:
        image = Image.open(io.BytesIO(image_bytes))
        image_format = image.format
        image = image.convert("RGB")
    except Exception:
        return {
            "verdict": "inconclusive",
            "confidence": 0.0,
            "reasons": [
                "Could not read image data. Please upload a valid JPEG or PNG image."
            ],
            "signals": {},
            "quality_status": "invalid",
            "quality_checks": {"image_readable": False},
            "model_version": MODEL_VERSION,
            "analysis_status": "insufficient_image_quality",
            "recapture_guidance": ["Upload a readable image of the entire note."],
        }

    width, height = image.size
    gray = np.asarray(image.convert("L"))

    edge_density = _edge_density(gray)
    texture = _texture_uniformity(gray)
    sharpness = _sharpness(image)
    resolution_score = min(1.0, (width * height) / (1200 * 600))

    brightness = float(gray.mean())
    contrast = float(gray.std())
    overexposed_ratio = float((gray >= 250).sum() / max(gray.size, 1))
    underexposed_ratio = float((gray <= 5).sum() / max(gray.size, 1))
    no_glare_ok = overexposed_ratio <= MAX_OVEREXPOSED_RATIO
    no_underexposure_ok = underexposed_ratio <= MAX_UNDEREXPOSED_RATIO
    lighting_ok = (
        MIN_BRIGHTNESS <= brightness <= MAX_BRIGHTNESS
        and contrast >= MIN_CONTRAST
        and no_glare_ok
        and no_underexposure_ok
    )

    long_side = max(width, height)
    short_side = max(min(width, height), 1)
    aspect_ratio = float(long_side / short_side)
    aspect_ratio_ok = MIN_ASPECT_RATIO <= aspect_ratio <= MAX_ASPECT_RATIO

    gradient_anisotropy = _gradient_anisotropy(gray)
    skew_ok = gradient_anisotropy <= MAX_GRADIENT_ANISOTROPY

    # Conservative framing heuristic: detail at the boundary may indicate clipping.
    strip = max(2, min(width, height) // 30)
    # Compare the boundary's edge activity against printed details across
    # the image. A busy boundary suggests the note may leave the frame.
    # A single-pixel dimension has no usable 2D framing information. Keep the
    # signal finite so even tiny, readable uploads can be serialized as JSON.
    if min(width, height) < 2:
        border_ratio = 0.0
        framing_ok = False
    else:
        boundary_edges = np.concatenate((
            np.abs(np.diff(gray[:strip, :].astype(np.float32), axis=1)).ravel(),
            np.abs(np.diff(gray[-strip:, :].astype(np.float32), axis=1)).ravel(),
            np.abs(np.diff(gray[:, :strip].astype(np.float32), axis=0)).ravel(),
            np.abs(np.diff(gray[:, -strip:].astype(np.float32), axis=0)).ravel(),
        ))
        total_edges = np.concatenate((
            np.abs(np.diff(gray.astype(np.float32), axis=1)).ravel(),
            np.abs(np.diff(gray.astype(np.float32), axis=0)).ravel(),
        ))
        border_ratio = float(boundary_edges.mean()) / max(float(total_edges.mean()), 1.0)
        framing_ok = border_ratio < MAX_BORDER_RATIO

    reasons = []
    if not lighting_ok:
        reasons.append("Lighting or contrast is insufficient for a reliable scan.")
    if not no_glare_ok:
        reasons.append("Bright glare or overexposed hotspots detected on the image.")
    if not no_underexposure_ok:
        reasons.append("Large dark or underexposed regions detected on the image.")
    if not framing_ok:
        reasons.append("The note may be clipped by the frame; check all four edges.")
    if not aspect_ratio_ok:
        reasons.append("Image aspect ratio does not match a typical rectangular banknote framing.")
    if not skew_ok:
        reasons.append("Strong directional gradient imbalance suggests perspective skew or motion blur.")

    # Image resolution check
    resolution_ok = resolution_score >= 0.5
    if not resolution_ok:
        reasons.append(
            "Image resolution is low. Retake the photo closer to the note."
        )

    # Edge detail check
    edge_detail_ok = edge_density >= 0.08
    if not edge_detail_ok:
        reasons.append(
            "Limited fine-detail information detected in the image."
        )

    # Texture check
    texture_ok = texture >= 30
    if not texture_ok:
        reasons.append(
            "Image texture detail is limited."
        )

    # Sharpness check
    sharpness_ok = sharpness >= 800
    if not sharpness_ok:
        reasons.append(
            "Image may be blurry. Fine details cannot be assessed reliably."
        )

    quality_checks = {
        "image_readable": True,
        "supported_format": image_format in ("JPEG", "PNG", "WEBP"),
        "sufficient_resolution": resolution_ok,
        "edge_detail_available": edge_detail_ok,
        "texture_detail_available": texture_ok,
        "sharpness_acceptable": sharpness_ok,
        "lighting_acceptable": lighting_ok,
        "no_glare_hotspots": no_glare_ok,
        "no_severe_underexposure": no_underexposure_ok,
        "aspect_ratio_plausible": aspect_ratio_ok,
        "skew_acceptable": skew_ok,
        "note_fully_visible": framing_ok,
    }

    quality_ok = (
        resolution_ok
        and edge_detail_ok
        and texture_ok
        and sharpness_ok
        and lighting_ok
        and no_glare_ok
        and no_underexposure_ok
        and aspect_ratio_ok
        and skew_ok
        and framing_ok
    )

    if not reasons:
        reasons.append(
            "Basic image-quality checks passed. Banknote authenticity has not been verified."
        )

    signals = {
        "width": width,
        "height": height,
        "format": image_format,
        "edge_density": round(edge_density, 4),
        "texture_std": round(texture, 2),
        "sharpness_variance": round(sharpness, 2),
        "resolution_score": round(resolution_score, 2),
        "mean_brightness": round(brightness, 2),
        "contrast_std": round(contrast, 2),
        "overexposed_ratio": round(overexposed_ratio, 4),
        "underexposed_ratio": round(underexposed_ratio, 4),
        "aspect_ratio": round(aspect_ratio, 3),
        "gradient_anisotropy": round(gradient_anisotropy, 3),
        "border_detail_ratio": round(border_ratio, 3),
    }

    return {
        # Heuristic image checks cannot determine authenticity.
        "verdict": "inconclusive",
        "confidence": 0.0,
        "reasons": reasons,
        "signals": signals,
        "quality_status": "acceptable" if quality_ok else "needs_retake",
        "quality_checks": quality_checks,
        "model_version": MODEL_VERSION,
        "analysis_status": "quality_only_model_unavailable" if quality_ok else "insufficient_image_quality",
        "recapture_guidance": [] if quality_ok else _recapture_guidance(quality_checks),
    }
