"""Bounded chunked PCM frame buffer and heuristic spectral-artifact scorer."""

from __future__ import annotations

from collections import deque
import math
import struct
from typing import Any


class BoundedAudioFrameBuffer:
    """Fixed-capacity ring buffer for 16-bit mono PCM chunks with oldest-frame eviction."""

    def __init__(
        self,
        *,
        max_bytes: int = 96_000,
        max_chunk_bytes: int = 32_000,
        sample_rate: int = 16_000,
    ) -> None:
        if max_bytes < 2 or max_chunk_bytes < 2 or sample_rate < 1:
            raise ValueError("Invalid audio buffer configuration")
        self.max_bytes = max_bytes
        self.max_chunk_bytes = min(max_chunk_bytes, max_bytes)
        self.sample_rate = sample_rate
        self._frames: deque[bytes] = deque()
        self._total_bytes = 0
        self._evicted_frames = 0
        self._seen_sequences: set[int] = set()

    @property
    def total_bytes(self) -> int:
        return self._total_bytes

    @property
    def evicted_frames(self) -> int:
        return self._evicted_frames

    def reset(self) -> None:
        self._frames.clear()
        self._total_bytes = 0
        self._evicted_frames = 0
        self._seen_sequences.clear()

    def append_chunk(self, pcm_bytes: bytes, *, sequence_id: int | None = None) -> dict[str, Any]:
        """Append a PCM16 chunk, rejecting oversized payloads and ignoring duplicate sequences."""
        if not isinstance(pcm_bytes, (bytes, bytearray)):
            raise ValueError("Audio chunk must be bytes")
        if len(pcm_bytes) > self.max_chunk_bytes:
            raise ValueError(
                f"Audio chunk size ({len(pcm_bytes)} bytes) exceeds max_chunk_bytes ({self.max_chunk_bytes})"
            )
        if sequence_id is not None:
            if sequence_id in self._seen_sequences:
                return {"accepted": False, "duplicate": True, "total_bytes": self._total_bytes}
            self._seen_sequences.add(sequence_id)

        raw = bytes(pcm_bytes)
        # Ensure 16-bit sample alignment by dropping trailing odd byte if present
        if len(raw) % 2 == 1:
            raw = raw[:-1]
        if not raw:
            return {"accepted": False, "duplicate": False, "total_bytes": self._total_bytes}

        while self._frames and self._total_bytes + len(raw) > self.max_bytes:
            dropped = self._frames.popleft()
            self._total_bytes -= len(dropped)
            self._evicted_frames += 1

        self._frames.append(raw)
        self._total_bytes += len(raw)
        return {
            "accepted": True,
            "duplicate": False,
            "total_bytes": self._total_bytes,
            "evicted_frames": self._evicted_frames,
        }

    def get_samples(self) -> list[float]:
        """Decode buffered PCM16LE bytes to normalized floats in [-1.0, 1.0]."""
        if self._total_bytes < 2:
            return []
        joined = b"".join(self._frames)
        usable = len(joined) - (len(joined) % 2)
        if usable < 2:
            return []
        ints = struct.unpack(f"<{usable // 2}h", joined[:usable])
        return [val / 32768.0 for val in ints]


def score_spectral_artifacts(samples: list[float], *, frame_size: int = 256) -> dict[str, Any]:
    """Compute a deterministic 0-100 heuristic spectral-artifact risk score from PCM samples."""
    if len(samples) < max(32, frame_size):
        return {
            "risk_score": 0,
            "risk_band": "insufficient_audio",
            "confidence": 0.0,
            "features": {
                "zcr_variance": 0.0,
                "silence_gap_uniformity": 0.0,
                "high_freq_rolloff_ratio": 0.0,
            },
            "uncertainty_note": "Insufficient audio samples for spectral-artifact heuristic scoring.",
        }

    frames = [
        samples[i : i + frame_size]
        for i in range(0, len(samples) - frame_size + 1, frame_size)
    ]

    zcr_values: list[float] = []
    silence_runs: list[int] = []
    current_silence = 0
    total_energy = 0.0
    high_freq_energy = 0.0

    for frame in frames:
        crossings = 0
        frame_energy = 0.0
        for idx, sample in enumerate(frame):
            frame_energy += sample * sample
            if idx > 0:
                prev = frame[idx - 1]
                if (prev < 0.0 <= sample) or (prev >= 0.0 > sample):
                    crossings += 1
                diff = sample - prev
                high_freq_energy += diff * diff
        total_energy += frame_energy
        zcr_values.append(crossings / max(1, len(frame) - 1))

        rms = math.sqrt(frame_energy / len(frame))
        if rms < 0.02:
            current_silence += 1
        elif current_silence > 0:
            silence_runs.append(current_silence)
            current_silence = 0
    if current_silence > 0:
        silence_runs.append(current_silence)

    mean_zcr = sum(zcr_values) / len(zcr_values)
    zcr_var = sum((z - mean_zcr) ** 2 for z in zcr_values) / len(zcr_values)

    if len(silence_runs) >= 2:
        mean_run = sum(silence_runs) / len(silence_runs)
        run_var = sum((r - mean_run) ** 2 for r in silence_runs) / len(silence_runs)
        silence_uniformity = max(0.0, min(1.0, 1.0 / (1.0 + run_var)))
    else:
        silence_uniformity = 0.5

    hf_ratio = high_freq_energy / (total_energy + 1e-9)
    normalized_hf = max(0.0, min(1.0, hf_ratio / 4.0))
    # Unnaturally flat ZCR variance can correlate with vocoder smoothing
    zcr_flatness = max(0.0, min(1.0, 1.0 - min(1.0, zcr_var / 0.02)))

    raw_score = 100.0 * (0.40 * zcr_flatness + 0.30 * silence_uniformity + 0.30 * normalized_hf)
    risk_score = int(round(max(0.0, min(100.0, raw_score))))
    confidence = round(min(0.85, 0.25 + 0.06 * len(frames)), 2)

    if risk_score >= 70:
        risk_band = "high_artifact_risk"
    elif risk_score >= 45:
        risk_band = "moderate_artifact_risk"
    else:
        risk_band = "low_artifact_risk"

    return {
        "risk_score": risk_score,
        "risk_band": risk_band,
        "confidence": confidence,
        "frames_evaluated": len(frames),
        "features": {
            "zcr_variance": round(zcr_var, 6),
            "silence_gap_uniformity": round(silence_uniformity, 4),
            "high_freq_rolloff_ratio": round(normalized_hf, 4),
        },
        "uncertainty_note": "Heuristic spectral-artifact score only; not definitive proof of synthetic audio.",
    }
