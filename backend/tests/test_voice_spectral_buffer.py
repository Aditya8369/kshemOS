"""Unit tests for bounded PCM frame buffer & spectral-artifact scorer (#1010)."""

from __future__ import annotations

import math
import struct

import pytest

from app.services.voice_spectral_buffer import BoundedAudioFrameBuffer, score_spectral_artifacts


def _sine_pcm(freq: float, n_samples: int, sample_rate: int = 16000) -> bytes:
    samples = [int(16000 * math.sin(2.0 * math.pi * freq * i / sample_rate)) for i in range(n_samples)]
    return struct.pack(f"<{len(samples)}h", *samples)


def test_bounded_buffer_evicts_oldest_and_deduplicates_sequences():
    buf = BoundedAudioFrameBuffer(max_bytes=100, max_chunk_bytes=60)
    c1 = b"\x01\x00" * 25  # 50 bytes
    c2 = b"\x02\x00" * 25  # 50 bytes
    c3 = b"\x03\x00" * 25  # 50 bytes -> evicts c1

    r1 = buf.append_chunk(c1, sequence_id=1)
    assert r1["accepted"] is True
    dup = buf.append_chunk(c1, sequence_id=1)
    assert dup["duplicate"] is True
    buf.append_chunk(c2, sequence_id=2)
    r3 = buf.append_chunk(c3, sequence_id=3)
    assert r3["evicted_frames"] == 1
    assert buf.total_bytes == 100

    with pytest.raises(ValueError, match="max_chunk_bytes"):
        buf.append_chunk(b"\x00" * 80)


def test_score_spectral_artifacts_is_deterministic_and_handles_edge_cases():
    short = score_spectral_artifacts([0.0] * 10)
    assert short["risk_band"] == "insufficient_audio"

    buf = BoundedAudioFrameBuffer(max_bytes=8192, max_chunk_bytes=8192)
    buf.append_chunk(_sine_pcm(440.0, 2048))
    samples = buf.get_samples()

    s1 = score_spectral_artifacts(samples, frame_size=256)
    s2 = score_spectral_artifacts(samples, frame_size=256)
    assert s1 == s2
    assert 0 <= s1["risk_score"] <= 100
    assert "not definitive proof" in s1["uncertainty_note"]
