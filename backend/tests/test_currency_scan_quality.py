"""Focused unit tests for extended currency_scan image-quality checks."""

import io
import math

import numpy as np
from PIL import Image

from app.services.currency_scan import analyze_currency_image


def _to_png_bytes(arr: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr.astype(np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def test_glare_hotspot_image_is_flagged_with_guidance():
    arr = np.full((300, 600, 3), 120, dtype=np.uint8)
    # Create a large blown-out white flash region (>12% of pixels)
    arr[50:220, 150:450, :] = 255
    result = analyze_currency_image(_to_png_bytes(arr))

    assert result["verdict"] == "inconclusive"
    assert result["quality_checks"]["no_glare_hotspots"] is False
    assert result["signals"]["overexposed_ratio"] > 0.12
    assert any("glare" in tip.lower() for tip in result["recapture_guidance"])


def test_extreme_aspect_ratio_crop_is_flagged():
    arr = np.full((100, 600, 3), 128, dtype=np.uint8)
    result = analyze_currency_image(_to_png_bytes(arr))

    assert result["quality_checks"]["aspect_ratio_plausible"] is False
    assert result["signals"]["aspect_ratio"] == 6.0


def test_tiny_image_returns_finite_signals():
    arr = np.full((1, 1, 3), 100, dtype=np.uint8)
    result = analyze_currency_image(_to_png_bytes(arr))

    for val in result["signals"].values():
        if isinstance(val, float):
            assert math.isfinite(val)
