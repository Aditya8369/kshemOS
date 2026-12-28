# Currency image-quality preflight

The `POST /api/currency/scan` endpoint validates supported JPEG, PNG and WebP images (max 5 MiB and 20 megapixels) and runs lightweight photo-quality checks. **It does not authenticate currency**; the authenticity verdict remains `inconclusive` and confidence `0.0` for every image.

## Additive response fields

Existing response keys (`verdict`, `confidence`, `reasons`, `signals`, `quality_status`, `quality_checks`, `model_version`, `analysis_status`) remain. `recapture_guidance` is an optional list of short user actions:

- `quality_status: acceptable`: existing `quality_only_model_unavailable` analysis status; empty guidance.
- `quality_status: needs_retake`: `analysis_status: insufficient_image_quality`; guidance derived from failed checks.
- `quality_status: invalid`: unreadable image and `insufficient_image_quality`; guidance to provide a readable image.

New `quality_checks` values `lighting_acceptable` and `note_fully_visible` are **heuristics only**. The latter uses boundary edge activity to warn about *possible* cropping, not proof that a note is present or completely visible. New `signals` (`mean_brightness`, `contrast_std`, `border_detail_ratio`) aid explanation and tuning. Thresholds have not been validated across real currency series, devices, or capture environments; synthetic fixtures test failure pathways, not production classification accuracy.

## Guided retake

The citizen scanner displays actionable suggestions for low resolution, poor illumination, blur, possible clipping, and weak printed details. Users can choose another image or launch a rear-facing camera capture where supported. Picking a new image clears the previous response before another scan.

For high-stakes decisions, seek verification from an authorized bank or financial institution. Never interpret an acceptable image-quality result as proof of genuine currency.

## Testing

`cd backend && python -m pytest tests/test_currency_scan.py`

The deterministic synthetic cases include a high-detail image with margins, a blurred image, a dark image and a boundary-clipped pattern; they also assert that the confidence is zero and the verdict remains inconclusive.
