const DTMF_FREQS = [697, 770, 852, 941, 1209, 1336, 1477, 1633];

export function decodeWavBuffer(arrayBuffer) {
    const view = new DataView(arrayBuffer);
    if (view.byteLength < 44) {
        throw new Error("File is too small to be a valid WAV recording.");
    }

    const riff = String.fromCharCode(
        view.getUint8(0),
        view.getUint8(1),
        view.getUint8(2),
        view.getUint8(3)
    );
    const wave = String.fromCharCode(
        view.getUint8(8),
        view.getUint8(9),
        view.getUint8(10),
        view.getUint8(11)
    );

    if (riff !== "RIFF" || wave !== "WAVE") {
        throw new Error("Unsupported format: please upload a PCM .wav file.");
    }

    let offset = 12;
    let numChannels = 1;
    let sampleRate = 16000;
    let bitsPerSample = 16;
    let dataOffset = -1;
    let dataSize = 0;

    while (offset + 8 <= view.byteLength) {
        const chunkId = String.fromCharCode(
            view.getUint8(offset),
            view.getUint8(offset + 1),
            view.getUint8(offset + 2),
            view.getUint8(offset + 3)
        );
        const chunkSize = view.getUint32(offset + 4, true);

        if (chunkId === "fmt ") {
            numChannels = view.getUint16(offset + 10, true);
            sampleRate = view.getUint32(offset + 12, true);
            bitsPerSample = view.getUint16(offset + 22, true);
        } else if (chunkId === "data") {
            dataOffset = offset + 8;
            dataSize = Math.min(chunkSize, view.byteLength - dataOffset);
            break;
        }
        offset += 8 + chunkSize;
    }

    if (dataOffset < 0 || dataSize <= 0) {
        throw new Error("WAV audio data chunk not found.");
    }

    const bytesPerSample = bitsPerSample / 8;
    const totalFrames = Math.floor(dataSize / (bytesPerSample * numChannels));
    const mono = new Float32Array(totalFrames);

    let cursor = dataOffset;
    for (let i = 0; i < totalFrames; i += 1) {
        let sum = 0;
        for (let ch = 0; ch < numChannels; ch += 1) {
            let val = 0;
            if (bitsPerSample === 16) {
                val = view.getInt16(cursor, true) / 32768;
            } else if (bitsPerSample === 8) {
                val = (view.getUint8(cursor) - 128) / 128;
            } else if (bitsPerSample === 32) {
                val = view.getInt32(cursor, true) / 2147483648;
            } else {
                throw new Error(`Unsupported WAV bit depth: ${bitsPerSample}-bit`);
            }
            sum += val;
            cursor += bytesPerSample;
        }
        mono[i] = sum / numChannels;
    }

    return { samples: mono, sampleRate };
}

function goertzelPower(samples, sampleRate, targetFreq) {
    const k = Math.round((samples.length * targetFreq) / sampleRate);
    const omega = (2 * Math.PI * k) / samples.length;
    const coeff = 2 * Math.cos(omega);
    let q0 = 0;
    let q1 = 0;
    let q2 = 0;

    for (let i = 0; i < samples.length; i += 1) {
        q0 = coeff * q1 - q2 + samples[i];
        q2 = q1;
        q1 = q0;
    }
    return q1 * q1 + q2 * q2 - q1 * q2 * coeff;
}

export function analyzeWavLocally(arrayBuffer, transcript = "") {
    const { samples, sampleRate } = decodeWavBuffer(arrayBuffer);
    const durationSeconds = Number((samples.length / sampleRate).toFixed(2));

    const frameLen = Math.max(128, Math.floor(0.03 * sampleRate));
    const hopLen = Math.max(64, Math.floor(0.015 * sampleRate));
    const minLag = Math.max(1, Math.floor(sampleRate / 320));
    const maxLag = Math.max(minLag + 1, Math.floor(sampleRate / 75));

    const pitches = [];
    for (let start = 0; start + frameLen < samples.length; start += hopLen) {
        let energy = 0;
        for (let i = 0; i < frameLen; i += 1) {
            const v = samples[start + i];
            energy += v * v;
        }
        const rms = Math.sqrt(energy / frameLen);
        if (rms < 0.015) continue;

        let bestLag = -1;
        let bestCorr = 0.35;
        for (let lag = minLag; lag < maxLag; lag += 1) {
            let corr = 0;
            for (let i = 0; i + lag < frameLen; i += 1) {
                corr += samples[start + i] * samples[start + i + lag];
            }
            const norm = corr / energy;
            if (norm > bestCorr) {
                bestCorr = norm;
                bestLag = lag;
            }
        }
        if (bestLag > 0) {
            pitches.push(sampleRate / bestLag);
        }
    }

    let meanPitch = 0;
    let pitchStd = 0;
    let flatnessIndex = 0.5;

    if (pitches.length >= 3) {
        meanPitch = pitches.reduce((a, b) => a + b, 0) / pitches.length;
        const variance =
            pitches.reduce((acc, p) => acc + (p - meanPitch) ** 2, 0) / pitches.length;
        pitchStd = Math.sqrt(variance);
        const cv = pitchStd / (meanPitch + 1e-6);
        flatnessIndex = Math.max(0, Math.min(1, 1 - cv / 0.22));
    }

    const pauseFrame = Math.max(64, Math.floor(0.02 * sampleRate));
    const pauseDurations = [];
    let silentFrames = 0;
    let totalFrames = 0;
    let run = 0;

    for (let start = 0; start + pauseFrame <= samples.length; start += pauseFrame) {
        totalFrames += 1;
        let sq = 0;
        for (let i = 0; i < pauseFrame; i += 1) {
            sq += samples[start + i] ** 2;
        }
        const rms = Math.sqrt(sq / pauseFrame);
        if (rms < 0.012) {
            silentFrames += 1;
            run += 1;
        } else if (run > 0) {
            const ms = run * 20;
            if (ms >= 120 && ms <= 2500) pauseDurations.push(ms);
            run = 0;
        }
    }

    let pauseUniformity = 0;
    if (pauseDurations.length >= 2) {
        const meanPause =
            pauseDurations.reduce((a, b) => a + b, 0) / pauseDurations.length;
        const stdPause = Math.sqrt(
            pauseDurations.reduce((acc, d) => acc + (d - meanPause) ** 2, 0) /
            pauseDurations.length
        );
        pauseUniformity = Math.max(
            0,
            Math.min(1, 1 - stdPause / (meanPause + 1e-6))
        );
    }

    const dtmfSlice = samples.slice(0, Math.min(samples.length, sampleRate * 2));
    let totalEnergy = 0;
    for (let i = 0; i < dtmfSlice.length; i += 1) {
        totalEnergy += dtmfSlice[i] ** 2;
    }
    const dtmfTones = [];
    if (totalEnergy > 1e-4) {
        for (const freq of DTMF_FREQS) {
            const power = goertzelPower(dtmfSlice, sampleRate, freq);
            if (power / (totalEnergy * dtmfSlice.length * 0.15) > 1.0) {
                dtmfTones.push(`${freq}Hz`);
            }
        }
    }

    let score = 0;
    const signals = [];

    if (flatnessIndex >= 0.68) {
        score += 42;
        signals.push({
            code: "FLAT_PITCH_CONTOUR",
            severity: "high",
            title: "Synthetic Monotone Pitch Contour",
            detail: `Pitch flatness index is ${flatnessIndex.toFixed(2)} (std ${pitchStd.toFixed(1)} Hz), typical of synthetic TTS.`,
        });
    } else if (flatnessIndex >= 0.45) {
        score += 20;
        signals.push({
            code: "LOW_PROSODIC_DRIFT",
            severity: "medium",
            title: "Reduced Natural Prosodic Drift",
            detail: `Pitch variation is narrower than conversational speech (flatness ${flatnessIndex.toFixed(2)}).`,
        });
    }

    if (pauseUniformity >= 0.72 && pauseDurations.length >= 2) {
        score += 28;
        signals.push({
            code: "METRONOMIC_PAUSES",
            severity: "high",
            title: "Unnatural Fixed-Cadence Pause Intervals",
            detail: `${pauseDurations.length} pauses showed ${(pauseUniformity * 100).toFixed(0)}% timing regularity.`,
        });
    }

    if (dtmfTones.length >= 2) {
        score += 25;
        signals.push({
            code: "IVR_DTMF_SIGNATURE",
            severity: "high",
            title: "Automated IVR / DTMF Dual-Tone Carrier",
            detail: `Detected keypad/IVR frequencies: ${dtmfTones.join(", ")}.`,
        });
    }

    const coerciveTerms = [
        "press 1",
        "cbi",
        "trai",
        "customs",
        "digital arrest",
        "parcel seized",
        "disconnect",
        "warrant",
    ];
    const lowerTx = String(transcript || "").toLowerCase();
    const matchedTerms = coerciveTerms.filter((t) => lowerTx.includes(t));
    if (matchedTerms.length > 0) {
        score += Math.min(25, matchedTerms.length * 10);
        signals.push({
            code: "COERCIVE_IVR_SCRIPT",
            severity: "critical",
            title: "Coercive Authority / Robocall Script Match",
            detail: `Transcript matched keywords: ${matchedTerms.join(", ")}.`,
        });
    }

    const likelihood = Math.min(100, score);
    let verdict = "natural_speech_profile";
    let recommendation =
        "Pitch contour and pause distribution align with organic human speech.";

    if (likelihood >= 65) {
        verdict = "likely_synthetic_or_ivr";
        recommendation =
            "High likelihood of AI voice synthesis or spoofed robocall IVR. Hang up immediately and verify independently.";
    } else if (likelihood >= 35) {
        verdict = "suspicious_cadence";
        recommendation =
            "Acoustic prosody shows artificial regularity. Treat caller identity claims as unverified.";
    }

    const step = Math.max(1, Math.floor(samples.length / 64));
    const envelope = [];
    for (let i = 0; i < samples.length && envelope.length < 64; i += step) {
        let peak = 0;
        for (let j = 0; j < step && i + j < samples.length; j += 1) {
            peak = Math.max(peak, Math.abs(samples[i + j]));
        }
        envelope.push(Number(peak.toFixed(3)));
    }

    return {
        verdict,
        synthetic_likelihood: likelihood,
        recommendation,
        acoustic_metrics: {
            duration_seconds: durationSeconds,
            sample_rate_hz: sampleRate,
            mean_pitch_hz: Number(meanPitch.toFixed(1)),
            pitch_std_hz: Number(pitchStd.toFixed(1)),
            pitch_flatness_index: Number(flatnessIndex.toFixed(3)),
            pause_count: pauseDurations.length,
            pause_uniformity: Number(pauseUniformity.toFixed(3)),
            silence_ratio: totalFrames
                ? Number((silentFrames / totalFrames).toFixed(3))
                : 0,
            dtmf_tones_detected: dtmfTones,
        },
        transcript_matches: matchedTerms,
        waveform_envelope: envelope,
        signals,
    };
}

export function generateSyntheticSampleWavBuffer(mode = "synthetic_ivr") {
    const sampleRate = 16000;
    const durationSec = 3.0;
    const totalSamples = Math.floor(sampleRate * durationSec);
    const pcm = new Int16Array(totalSamples);

    for (let i = 0; i < totalSamples; i += 1) {
        const t = i / sampleRate;
        const cyclePos = t % 0.75;
        if (cyclePos > 0.55) {
            pcm[i] = 0;
            continue;
        }

        if (mode === "synthetic_ivr") {
            const baseFreq = 165.0;
            let sample =
                0.45 * Math.sin(2 * Math.PI * baseFreq * t) +
                0.2 * Math.sin(2 * Math.PI * baseFreq * 2 * t);
            if (t < 0.45) {
                sample +=
                    0.25 * Math.sin(2 * Math.PI * 697 * t) +
                    0.25 * Math.sin(2 * Math.PI * 1209 * t);
            }
            pcm[i] = Math.max(-32767, Math.min(32767, Math.round(sample * 24000)));
        } else {
            const pitch = 145 + 38 * Math.sin(2 * Math.PI * 1.4 * t) + 12 * Math.cos(5.3 * t);
            const sample =
                0.55 * Math.sin(2 * Math.PI * pitch * t) +
                0.25 * Math.sin(2 * Math.PI * pitch * 2 * t);
            pcm[i] = Math.max(-32767, Math.min(32767, Math.round(sample * 22000)));
        }
    }

    const dataByteLength = pcm.length * 2;
    const buffer = new ArrayBuffer(44 + dataByteLength);
    const view = new DataView(buffer);

    const writeStr = (offset, str) => {
        for (let i = 0; i < str.length; i += 1) {
            view.setUint8(offset + i, str.charCodeAt(i));
        }
    };

    writeStr(0, "RIFF");
    view.setUint32(4, 36 + dataByteLength, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, dataByteLength, true);

    for (let i = 0; i < pcm.length; i += 1) {
        view.setInt16(44 + i * 2, pcm[i], true);
    }

    return buffer;
}