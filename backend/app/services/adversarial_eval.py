"""Isolated adversarial robustness evaluation; never invokes production workflows."""

from __future__ import annotations

import hashlib
import json
import random
import uuid
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from urllib.parse import quote

EVALUATOR_VERSION = "1.0.0"
CASE_SCHEMA_VERSION = "1.0"
CONFUSABLES = str.maketrans({
    "a": "\u0430", "e": "\u0435", "o": "\u043e",
    "p": "\u0440", "c": "\u0441", "x": "\u0445",
})


def _hash(value: Any) -> str:
    if isinstance(value, bytes):
        raw = value
    else:
        raw = str(value).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def transform_text(sample: str, family: str) -> str:
    if not isinstance(sample, str):
        raise ValueError("Text sample must be a string")
    if len(sample) > 100_000:
        raise ValueError("Sample exceeds evaluation size limit")

    if family == "whitespace":
        return " \t".join(sample.split())
    if family == "unicode_confusables":
        return sample.translate(CONFUSABLES)
    if family == "segmentation":
        return " ".join(sample[i:i + 3] for i in range(0, len(sample), 3))
    raise ValueError("Unsupported text transformation")


def transform_url(sample: str, family: str) -> str:
    if not isinstance(sample, str) or len(sample) > 4096:
        raise ValueError("Invalid URL sample")

    if family == "mixed_case":
        return "".join(
            char.upper() if i % 2 else char.lower()
            for i, char in enumerate(sample)
        )
    if family == "encoded_path":
        head, separator, tail = sample.partition("://")
        if not separator:
            raise ValueError("URL must include a scheme")
        host, slash, path = tail.partition("/")
        return head + separator + host + quote(slash + path, safe="")
    if family == "redirect_wrapper":
        return "https://evaluation.invalid/redirect?target=" + quote(sample, safe="")
    raise ValueError("Unsupported URL transformation")


def transform_image(sample: bytes, family: str) -> bytes:
    from PIL import Image, ImageEnhance

    if not isinstance(sample, bytes) or len(sample) > 5_000_000:
        raise ValueError("Image must be bytes under 5 MB")

    try:
        with Image.open(BytesIO(sample)) as image:
            image.load()
            image = image.convert("RGB")
            if image.width * image.height > 20_000_000:
                raise ValueError("Image dimensions exceed evaluation limit")

            if family == "resize":
                image.thumbnail((1024, 1024))
            elif family == "compression":
                output = BytesIO()
                image.save(output, format="JPEG", quality=65)
                return output.getvalue()
            elif family == "visual_noise":
                image = ImageEnhance.Brightness(image).enhance(1.03)
            else:
                raise ValueError("Unsupported image transformation")

            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
    except (OSError, ValueError):
        raise
    except Exception as exc:
        raise ValueError("Invalid image sample") from exc


def transform_audio(sample: bytes, family: str) -> bytes:
    import numpy as np
    from scipy.io import wavfile
    from scipy.signal import resample_poly

    if not isinstance(sample, bytes) or len(sample) > 10_000_000:
        raise ValueError("Audio must be bytes under 10 MB")

    try:
        rate, audio = wavfile.read(BytesIO(sample))
        if rate <= 0 or audio.size > 5_000_000:
            raise ValueError("Audio exceeds evaluation limits")

        if family == "resampling":
            audio = resample_poly(audio, 2, 1, axis=0)
            rate = int(rate * 2)
        elif family == "background_noise":
            if not np.issubdtype(audio.dtype, np.integer):
                audio = audio.astype(np.float32)
                scale = max(float(np.max(np.abs(audio))), 1.0)
                audio = audio + np.random.default_rng(42).normal(
                    0, scale * 0.005, audio.shape
                )
            else:
                info = np.iinfo(audio.dtype)
                noise = np.random.default_rng(42).normal(
                    0, max(abs(info.min), info.max) * 0.001, audio.shape
                )
                audio = np.clip(audio.astype(np.float64) + noise,
                                info.min, info.max).astype(audio.dtype)
        elif family == "segment_boundary":
            # Add a deterministic 5 ms silent boundary at the midpoint.
            # This simulates segmentation padding without executing content.
            midpoint = len(audio) // 2
            silence_frames = max(1, int(rate * 0.005))
            silence_shape = (silence_frames,) + audio.shape[1:]
            silence = np.zeros(silence_shape, dtype=audio.dtype)
            audio = np.concatenate(
                (audio[:midpoint], silence, audio[midpoint:]), axis=0
            )
        else:
            raise ValueError("Unsupported audio transformation")

        output = BytesIO()
        wavfile.write(output, rate, audio)
        return output.getvalue()
    except (ValueError, OSError):
        raise
    except Exception as exc:
        raise ValueError("Invalid WAV audio sample") from exc


TRANSFORMS = {
    "text": {
        "whitespace": transform_text,
        "unicode_confusables": transform_text,
        "segmentation": transform_text,
    },
    "url": {
        "mixed_case": transform_url,
        "encoded_path": transform_url,
        "redirect_wrapper": transform_url,
    },
    "image": {
        "resize": transform_image,
        "compression": transform_image,
        "visual_noise": transform_image,
    },
    "audio": {
        "resampling": transform_audio,
        "background_noise": transform_audio,
        "segment_boundary": transform_audio,
    },
}


class EvaluationCaseRegistry:
    """In-memory evaluation cases, separate from production incident stores."""

    def __init__(self):
        self._cases: dict[str, dict] = {}

    def add(self, modality: str, sample: Any, expected_label: bool,
            provenance: str, contributor: str) -> dict:
        if modality not in TRANSFORMS:
            raise ValueError("Unsupported modality")
        if not isinstance(expected_label, bool):
            raise ValueError("Expected label must be boolean")
        if not isinstance(provenance, str) or not provenance.strip():
            raise ValueError("Provenance is required")
        if not isinstance(contributor, str) or not contributor.strip():
            raise ValueError("Contributor is required")
        if not isinstance(sample, (str, bytes)):
            raise ValueError("Sample must be text or bytes")
        if len(sample) > 10_000_000:
            raise ValueError("Sample exceeds size limit")

        case_id = str(uuid.uuid4())
        case = {
            "schema_version": CASE_SCHEMA_VERSION,
            "id": case_id,
            "modality": modality,
            "sample": sample,
            "sample_sha256": _hash(sample),
            "expected_label": expected_label,
            "provenance": provenance,
            "contributor": contributor,
            "status": "pending",
        }
        self._cases[case_id] = case
        return {k: v for k, v in case.items() if k != "sample"}

    def review(self, case_id: str, reviewer: str, accept: bool) -> dict:
        case = self._cases.get(case_id)
        if case is None:
            raise KeyError("Evaluation case not found")
        if case["status"] != "pending":
            raise ValueError("Case has already been reviewed")
        if not reviewer or reviewer == case["contributor"]:
            raise ValueError("Independent reviewer required")
        if not isinstance(accept, bool):
            raise ValueError("Review decision must be boolean")

        case["status"] = "accepted" if accept else "rejected"
        case["reviewer"] = reviewer
        return {k: v for k, v in case.items() if k != "sample"}

    def accepted_cases(self) -> list[dict]:
        # Return snapshots so callers cannot mutate registry labels or metadata.
        return [
            dict(case)
            for case in self._cases.values()
            if case["status"] == "accepted"
        ]


def calculate_metrics(rows: list[dict], attempted: int | None = None) -> dict:
    tp = sum(r["expected"] and r["predicted"] for r in rows)
    tn = sum(not r["expected"] and not r["predicted"] for r in rows)
    fp = sum(not r["expected"] and r["predicted"] for r in rows)
    fn = sum(r["expected"] and not r["predicted"] for r in rows)
    total = len(rows)
    attempted = total if attempted is None else attempted
    if attempted < total:
        raise ValueError("Attempted evaluations cannot be fewer than results")

    return {
        "total": total,
        "true_positive": tp,
        "true_negative": tn,
        "false_positive": fp,
        "false_negative": fn,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
        "false_negative_rate": fn / (fn + tp) if fn + tp else 0.0,
        "coverage": total / attempted if attempted else 0.0,
        "attempted": attempted,
    }


class EvaluationCancelled(Exception):
    """Raised when an evaluation run is cancelled by its caller."""


def run_evaluation(cases: list[dict], detector, *,
                   detector_version: str, ruleset_version: str,
                   model_version: str, baseline: dict | None = None,
                   max_cases: int = 500,
                   max_total_bytes: int = 20_000_000,
                   cancel_check=None) -> dict:
    """Detector is an injected callable; no production workflow is invoked."""
    if not all(isinstance(v, str) and v.strip() for v in
               (detector_version, ruleset_version, model_version)):
        raise ValueError("Pinned detector, ruleset and model versions required")

    if not isinstance(cases, list):
        raise ValueError("Cases must be provided as a list")
    if not isinstance(max_cases, int) or isinstance(max_cases, bool) or max_cases < 1:
        raise ValueError("max_cases must be a positive integer")
    if not isinstance(max_total_bytes, int) or isinstance(max_total_bytes, bool) or max_total_bytes < 1:
        raise ValueError("max_total_bytes must be a positive integer")
    if cancel_check is not None and not callable(cancel_check):
        raise ValueError("cancel_check must be callable")

    accepted = [case for case in cases if case.get("status") == "accepted"]
    if len(accepted) > max_cases:
        raise ValueError("Evaluation case limit exceeded")

    total_bytes = sum(
        len(case.get("sample", b"")) if isinstance(case.get("sample"), (str, bytes)) else max_total_bytes + 1
        for case in accepted
    )
    if total_bytes > max_total_bytes:
        raise ValueError("Evaluation data-size limit exceeded")

    attempted_by_modality = {}
    for case in accepted:
        modality = case.get("modality")
        if modality not in TRANSFORMS:
            raise ValueError("Unsupported evaluation modality")
        attempted_by_modality[modality] = (
            attempted_by_modality.get(modality, 0) + len(TRANSFORMS[modality])
        )

    attempted_total = sum(attempted_by_modality.values())
    rows = []
    failures = []

    for case in accepted:
        modality = case["modality"]
        for family, transformer in TRANSFORMS[modality].items():
            if cancel_check is not None and cancel_check():
                raise EvaluationCancelled("Evaluation cancelled")
            try:
                transformed = transformer(case["sample"], family)
                result = detector(modality, transformed)
                prediction = (
                    result.get("is_scam") if isinstance(result, dict) else result
                )
                if not isinstance(prediction, bool):
                    raise ValueError("Detector must return a boolean or is_scam")
                rows.append({
                    "case_id": case["id"],
                    "modality": modality,
                    "transformation": family,
                    "severity": "controlled",
                    "expected": case["expected_label"],
                    "predicted": prediction,
                    "original_sha256": case["sample_sha256"],
                    "transformed_sha256": _hash(transformed),
                })
            except Exception as exc:
                failures.append({
                    "case_id": case["id"],
                    "modality": modality,
                    "transformation": family,
                    "error": type(exc).__name__,
                })

    grouped = {}
    for modality, attempted in attempted_by_modality.items():
        modality_rows = [r for r in rows if r["modality"] == modality]
        grouped[modality] = calculate_metrics(modality_rows, attempted)

    report = {
        "report_version": "1.0",
        "evaluator_version": EVALUATOR_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset_version": CASE_SCHEMA_VERSION,
        "detector_version": detector_version,
        "ruleset_version": ruleset_version,
        "model_version": model_version,
        "overall": calculate_metrics(rows, attempted_total),
        "by_modality": grouped,
        "by_transformation": {},
        "by_severity": {},
        "failures": failures,
        "execution_limits": {
            "max_cases": max_cases,
            "max_total_bytes": max_total_bytes,
            "attempted": attempted_total,
            "completed": len(rows),
        },
        "results": rows,
    }

    for family in sorted({r["transformation"] for r in rows}):
        report["by_transformation"][family] = calculate_metrics(
            [r for r in rows if r["transformation"] == family]
        )

    for severity in sorted({r["severity"] for r in rows}):
        report["by_severity"][severity] = calculate_metrics(
            [r for r in rows if r["severity"] == severity]
        )

    if baseline is not None:
        report["baseline_comparison"] = {
            key: report["overall"][key] - baseline.get(key, 0.0)
            for key in ("precision", "recall", "false_positive_rate",
                        "false_negative_rate")
        }

    canonical = json.dumps(report, sort_keys=True, default=str).encode()
    report["report_sha256"] = hashlib.sha256(canonical).hexdigest()
    return report
