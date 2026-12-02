import io
import wave
import numpy as np
from scipy.signal import find_peaks, welch

DTMF_LOW_FREQS = (697.0, 770.0, 852.0, 941.0)
DTMF_HIGH_FREQS = (1209.0, 1336.0, 1477.0, 1633.0)


def _decode_pcm_wav(wav_bytes: bytes) -> tuple[np.ndarray, int]:
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            sample_rate = wf.getframerate()
            frame_count = wf.getnframes()
            raw_frames = wf.readframes(frame_count)
    except wave.Error as exc:
        raise ValueError(f"Invalid or unsupported WAV container: {exc}") from exc

    if sample_rate <= 0 or frame_count == 0:
        raise ValueError("WAV file contains no audio samples")

    if sample_width == 1:
        samples = np.frombuffer(raw_frames, dtype=np.uint8).astype(np.float32)
        samples = (samples - 128.0) / 128.0
    elif sample_width == 2:
        samples = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported PCM bit depth: {sample_width * 8}-bit")

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    return samples, sample_rate


def _estimate_pitch_contour(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    frame_len = max(128, int(0.03 * sample_rate))
    hop_len = max(64, int(0.015 * sample_rate))
    min_lag = max(1, int(sample_rate / 320.0))
    max_lag = max(min_lag + 1, int(sample_rate / 75.0))

    pitches = []
    window = np.hanning(frame_len)

    for start in range(0, len(samples) - frame_len, hop_len):
        frame = samples[start : start + frame_len]
        rms = float(np.sqrt(np.mean(frame ** 2)))
        if rms < 0.015:
            continue

        windowed = (frame - np.mean(frame)) * window
        autocorr = np.correlate(windowed, windowed, mode="full")[frame_len - 1 :]
        if autocorr[0] <= 1e-8:
            continue

        norm_ac = autocorr / autocorr[0]
        if max_lag >= len(norm_ac):
            continue

        segment = norm_ac[min_lag:max_lag]
        peak_idx = int(np.argmax(segment))
        if segment[peak_idx] > 0.35:
            lag = min_lag + peak_idx
            pitches.append(sample_rate / lag)

    return np.array(pitches, dtype=np.float32)


def _analyze_pauses(samples: np.ndarray, sample_rate: int) -> dict:
    frame_len = max(64, int(0.02 * sample_rate))
    trimmed = samples[: (len(samples) // frame_len) * frame_len]
    if len(trimmed) == 0:
        return {"pause_count": 0, "pause_uniformity": 0.0, "silence_ratio": 0.0}

    frames = trimmed.reshape(-1, frame_len)
    energies = np.sqrt(np.mean(frames ** 2, axis=1))
    is_silent = energies < 0.012
    silence_ratio = float(np.mean(is_silent))

    pause_durations_ms = []
    run = 0
    for silent in is_silent:
        if silent:
            run += 1
        elif run > 0:
            dur_ms = run * 20.0
            if 120.0 <= dur_ms <= 2500.0:
                pause_durations_ms.append(dur_ms)
            run = 0

    if len(pause_durations_ms) >= 2:
        arr = np.array(pause_durations_ms, dtype=np.float32)
        cv = float(np.std(arr) / (np.mean(arr) + 1e-6))
        uniformity = float(np.clip(1.0 - cv, 0.0, 1.0))
    else:
        uniformity = 0.0

    return {
        "pause_count": len(pause_durations_ms),
        "pause_uniformity": round(uniformity, 3),
        "silence_ratio": round(silence_ratio, 3),
    }


def _detect_dtmf_tones(samples: np.ndarray, sample_rate: int) -> list[str]:
    if len(samples) < 512 or sample_rate < 4000:
        return []

    nperseg = min(2048, len(samples))
    freqs, psd = welch(samples, fs=sample_rate, nperseg=nperseg)
    if len(psd) == 0 or np.max(psd) <= 0:
        return []

    norm_psd = psd / np.max(psd)
    peaks, _ = find_peaks(norm_psd, height=0.28, prominence=0.18)
    peak_freqs = freqs[peaks]

    detected = []
    for target in (*DTMF_LOW_FREQS, *DTMF_HIGH_FREQS):
        if any(abs(pf - target) <= 14.0 for pf in peak_freqs):
            detected.append(f"{int(target)}Hz")

    return detected


def analyze_wav_cadence(wav_bytes: bytes, transcript: str | None = None) -> dict:
    samples, sample_rate = _decode_pcm_wav(wav_bytes)
    duration_sec = round(len(samples) / sample_rate, 2)

    pitches = _estimate_pitch_contour(samples, sample_rate)
    if len(pitches) >= 3:
        mean_f0 = float(np.mean(pitches))
        std_f0 = float(np.std(pitches))
        pitch_cv = std_f0 / (mean_f0 + 1e-6)
        flatness_index = float(np.clip(1.0 - (pitch_cv / 0.22), 0.0, 1.0))
    else:
        mean_f0 = 0.0
        std_f0 = 0.0
        flatness_index = 0.5

    pause_metrics = _analyze_pauses(samples, sample_rate)
    dtmf_tones = _detect_dtmf_tones(samples, sample_rate)

    score = 0
    signals = []

    if flatness_index >= 0.68:
        score += 42
        signals.append(
            {
                "code": "FLAT_PITCH_CONTOUR",
                "severity": "high",
                "title": "Synthetic Monotone Pitch Contour",
                "detail": f"Fundamental frequency variance is unusually tight (flatness {flatness_index:.2f}, std {std_f0:.1f} Hz), typical of neural TTS.",
            }
        )
    elif flatness_index >= 0.45:
        score += 20
        signals.append(
            {
                "code": "LOW_PROSODIC_DRIFT",
                "severity": "medium",
                "title": "Reduced Natural Prosodic Drift",
                "detail": f"Pitch modulation sits below natural conversational range (flatness {flatness_index:.2f}).",
            }
        )

    if pause_metrics["pause_uniformity"] >= 0.72 and pause_metrics["pause_count"] >= 2:
        score += 28
        signals.append(
            {
                "code": "METRONOMIC_PAUSES",
                "severity": "high",
                "title": "Unnatural Fixed-Cadence Pause Intervals",
                "detail": f"Detected {pause_metrics['pause_count']} inter-clause pauses with {pause_metrics['pause_uniformity'] * 100:.0f}% timing regularity.",
            }
        )

    if len(dtmf_tones) >= 2:
        score += 25
        signals.append(
            {
                "code": "IVR_DTMF_SIGNATURE",
                "severity": "high",
                "title": "Automated IVR / DTMF Dual-Tone Carrier",
                "detail": f"Detected telecom keypad/IVR carrier frequencies ({', '.join(dtmf_tones)}) used in robocall spoofing.",
            }
        )

    coercive_terms = (
        "press 1",
        "cbi",
        "trai",
        "customs",
        "digital arrest",
        "parcel seized",
        "disconnect",
        "warrant",
    )
    cleaned_transcript = (transcript or "").strip()
    matched_terms = [
        term for term in coercive_terms if term in cleaned_transcript.lower()
    ]
    if matched_terms:
        score += min(25, len(matched_terms) * 10)
        signals.append(
            {
                "code": "COERCIVE_IVR_SCRIPT",
                "severity": "critical",
                "title": "Coercive Authority / Robocall Script Match",
                "detail": f"Transcript correlates with automated extortion lures: {', '.join(matched_terms)}.",
            }
        )

    likelihood_score = min(100, score)
    if likelihood_score >= 65:
        verdict = "likely_synthetic_or_ivr"
        recommendation = "High likelihood of AI voice synthesis or spoofed robocall IVR. Hang up immediately and verify via official agency channels."
    elif likelihood_score >= 35:
        verdict = "suspicious_cadence"
        recommendation = "Acoustic prosody shows artificial regularity. Treat caller identity claims as unverified."
    else:
        verdict = "natural_speech_profile"
        recommendation = "Pitch contour and pause distribution align with organic human speech."

    step = max(1, len(samples) // 64)
    waveform_envelope = [
        round(float(np.max(np.abs(samples[i : i + step]))), 3)
        for i in range(0, len(samples), step)
    ][:64]

    return {
        "verdict": verdict,
        "synthetic_likelihood": likelihood_score,
        "recommendation": recommendation,
        "acoustic_metrics": {
            "duration_seconds": duration_sec,
            "sample_rate_hz": sample_rate,
            "mean_pitch_hz": round(mean_f0, 1),
            "pitch_std_hz": round(std_f0, 1),
            "pitch_flatness_index": round(flatness_index, 3),
            "pause_count": pause_metrics["pause_count"],
            "pause_uniformity": pause_metrics["pause_uniformity"],
            "silence_ratio": pause_metrics["silence_ratio"],
            "dtmf_tones_detected": dtmf_tones,
        },
        "transcript_matches": matched_terms,
        "waveform_envelope": waveform_envelope,
        "signals": signals,
    }