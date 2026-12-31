import { useState } from "react";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

const VIRTUAL_CAM_SIGS = [
    "obs virtual camera",
    "obs-camera",
    "manycam",
    "snap camera",
    "droidcam",
    "iriun webcam",
    "epoccam",
    "v4l2loopback",
    "deepfacelive",
    "deep-live-cam",
    "splitcam",
    "youcam",
    "xsplit vcam",
    "avatarify",
];

const EMULATOR_SIGS = [
    "bluestacks",
    "noxplayer",
    "ldplayer",
    "genymotion",
    "headlesschrome",
    "puppeteer",
    "playwright",
    "selenium",
];

const PIN_STATE_MAP = {
    "11": "Delhi",
    "12": "Haryana",
    "20": "Uttar Pradesh",
    "30": "Rajasthan",
    "38": "Gujarat",
    "40": "Maharashtra",
    "41": "Maharashtra",
    "44": "Maharashtra",
    "50": "Telangana",
    "56": "Karnataka",
    "60": "Tamil Nadu",
    "70": "West Bengal",
    "80": "Bihar",
    "83": "Jharkhand",
};

const LOCAL_CHECKLIST = [
    "Confirm physical live movement and spoken OTP/digits under RBI V-CIP norms.",
    "Reject sessions using virtual camera drivers (OBS, ManyCam, DroidCam, v4l2loopback, DeepFaceLive).",
    "Cross-check GPS, IP geolocation, and declared PIN code; block VPN/proxy exit nodes outside India.",
    "Inspect frame-drop regularity and A/V lip-sync drift for looped video replay attacks.",
];

const SAMPLE_SESSIONS = [
    {
        label: "OBS Virtual Camera + VPN Replay Attack",
        session_id: "VKYC-2026-8841",
        camera_device_label: "OBS Virtual Camera (DirectShow)",
        user_agent: "Mozilla/5.0 HeadlessChrome/128.0 Windows NT 10.0",
        declared_pin_code: "411038",
        ip_city_state: "Bengaluru, Karnataka",
        gps_country: "IN",
        ip_to_gps_distance_km: 840,
        vpn_or_proxy_detected: true,
        frame_drop_pct: 22.4,
        frame_drop_regularity_score: 0.86,
        av_sync_drift_ms: 340,
        liveness_challenge_passed: false,
        screen_share_or_mirror_active: true,
    },
    {
        label: "Standard Mobile V-KYC Session",
        session_id: "VKYC-2026-8842",
        camera_device_label: "camera2 1, facing front",
        user_agent: "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36",
        declared_pin_code: "411038",
        ip_city_state: "Pune, Maharashtra",
        gps_country: "IN",
        ip_to_gps_distance_km: 14,
        vpn_or_proxy_detected: false,
        frame_drop_pct: 1.8,
        frame_drop_regularity_score: 0.12,
        av_sync_drift_ms: 25,
        liveness_challenge_passed: true,
        screen_share_or_mirror_active: false,
    },
];

function auditLocally(input) {
    const camLower = String(input.camera_device_label || "").toLowerCase();
    const uaLower = String(input.user_agent || "").toLowerCase();
    const pin = String(input.declared_pin_code || "").replace(/\D/g, "");
    const ipLoc = String(input.ip_city_state || "").trim();
    const country = String(input.gps_country || "IN").trim().toUpperCase();
    const distKm = Number(input.ip_to_gps_distance_km) || 0;
    const dropPct = Number(input.frame_drop_pct) || 0;
    const dropReg = Number(input.frame_drop_regularity_score) || 0;
    const syncMs = Number(input.av_sync_drift_ms) || 0;

    let score = 0;
    const flags = [];

    const camHits = VIRTUAL_CAM_SIGS.filter((s) => camLower.includes(s));
    if (camHits.length > 0) {
        score += 55;
        flags.push({
            code: "VIRTUAL_CAMERA_DRIVER_DETECTED",
            severity: "critical",
            title: `Virtual Camera / Injection Driver (${camHits.join(", ")})`,
            detail: "Stream originates from a virtual camera driver rather than a hardware sensor.",
        });
    }

    const emuHits = EMULATOR_SIGS.filter((s) => `${uaLower} ${camLower}`.includes(s));
    if (emuHits.length > 0) {
        score += 36;
        flags.push({
            code: "EMULATOR_OR_AUTOMATION_CLIENT",
            severity: "critical",
            title: `Emulator / Headless Automation Detected (${emuHits.join(", ")})`,
            detail: "Browser/client environment is inconsistent with genuine customer V-KYC.",
        });
    }

    if (input.screen_share_or_mirror_active) {
        score += 30;
        flags.push({
            code: "SCREEN_SHARE_ACTIVE_DURING_VKYC",
            severity: "critical",
            title: "Screen-Sharing / Remote Mirroring Active",
            detail: "Indicates mule onboarding coercion or third-party session control.",
        });
    }

    if (!input.liveness_challenge_passed) {
        score += 42;
        flags.push({
            code: "LIVENESS_CHALLENGE_FAILED",
            severity: "critical",
            title: "Randomized Liveness Challenge Failed",
            detail: "Applicant failed randomized head-turn, blink, or spoken-digit check.",
        });
    }

    if (country && country !== "IN") {
        score += 45;
        flags.push({
            code: "NON_INDIA_GPS_COUNTRY",
            severity: "critical",
            title: `GPS Origin Outside India (${country})`,
            detail: "RBI V-CIP guidelines require customer presence in India.",
        });
    }

    if (input.vpn_or_proxy_detected) {
        score += 30;
        flags.push({
            code: "VPN_OR_PROXY_EXIT_NODE",
            severity: "high",
            title: "Active VPN / Proxy / Datacenter IP Detected",
            detail: "Obscures true network origin.",
        });
    }

    if (distKm >= 300) {
        score += 34;
        flags.push({
            code: "SEVERE_IP_GPS_DELTA",
            severity: "critical",
            title: `Large IP-to-GPS Geolocation Delta (${distKm} km)`,
            detail: "GPS coordinates diverge significantly from IP geolocation.",
        });
    }

    const inferredState = pin.length === 6 ? PIN_STATE_MAP[pin.slice(0, 2)] || null : null;
    if (inferredState && ipLoc && !ipLoc.toLowerCase().includes(inferredState.toLowerCase())) {
        score += 22;
        flags.push({
            code: "PIN_TO_IP_STATE_MISMATCH",
            severity: "high",
            title: `Declared PIN State (${inferredState}) ≠ IP Location (${ipLoc})`,
            detail: `PIN ${pin} maps to ${inferredState}, conflicting with IP region.`,
        });
    }

    if (dropReg >= 0.7) {
        score += 28;
        flags.push({
            code: "PERIODIC_FRAME_DROP_REPLAY_SIGNATURE",
            severity: "high",
            title: `Periodic Frame-Drop Regularity (${dropReg.toFixed(2)})`,
            detail: "Uniform drop intervals match looped video or virtual-camera buffers.",
        });
    }

    if (dropPct >= 18) {
        score += 14;
        flags.push({
            code: "HIGH_FRAME_DROP_RATE",
            severity: "medium",
            title: `Elevated Frame-Drop Rate (${dropPct}%)`,
            detail: "Degrades deepfake and liveness inspection confidence.",
        });
    }

    if (Math.abs(syncMs) >= 250) {
        score += 24;
        flags.push({
            code: "AUDIO_VIDEO_SYNC_DRIFT",
            severity: "high",
            title: `Audio-Video Lip-Sync Drift (${syncMs} ms)`,
            detail: "Offset may indicate dubbed replay or real-time voice cloning.",
        });
    }

    const clamped = Math.min(100, score);
    return {
        session_id: input.session_id || "VKYC-UNSPECIFIED",
        inferred_pin_state: inferredState,
        risk_score: clamped,
        risk_band: clamped >= 65 ? "critical" : clamped >= 35 ? "high" : "low",
        verdict:
            clamped >= 65
                ? "reject_vkyc_bypass_suspected"
                : clamped >= 35
                    ? "manual_compliance_review_required"
                    : "session_telemetry_normal",
        recommendation:
            clamped >= 65
                ? "REJECT / HOLD ACCOUNT ACTIVATION. High-confidence virtual camera or replay bypass detected."
                : clamped >= 35
                    ? "Route to concurrent-audit manual review before enabling full limits."
                    : "No overt V-KYC bypass markers detected.",
        flags,
        compliance_checklist: LOCAL_CHECKLIST,
    };
}

export default function VkycBypassAuditorView() {
    const [form, setForm] = useState(SAMPLE_SESSIONS[0]);
    const [engineMode, setEngineMode] = useState("local");
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const [result, setResult] = useState(() => auditLocally(SAMPLE_SESSIONS[0]));

    function updateField(field, value) {
        setForm((prev) => ({ ...prev, [field]: value }));
    }

    function applySample(sample) {
        setForm({ ...sample });
        setError("");
        setResult(auditLocally(sample));
        setEngineMode("local");
    }

    async function handleAudit(e) {
        e.preventDefault();
        setError("");
        const payload = {
            ...form,
            ip_to_gps_distance_km: Number(form.ip_to_gps_distance_km) || 0,
            frame_drop_pct: Number(form.frame_drop_pct) || 0,
            frame_drop_regularity_score: Number(form.frame_drop_regularity_score) || 0,
            av_sync_drift_ms: Number(form.av_sync_drift_ms) || 0,
        };

        if (API_BASE) {
            setLoading(true);
            try {
                const res = await fetch(`${API_BASE}/api/vkyc/audit`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(payload),
                });
                if (res.ok) {
                    setResult(await res.json());
                    setEngineMode("backend");
                    setLoading(false);
                    return;
                }
                const errJson = await res.json().catch(() => ({}));
                if (res.status === 400 && errJson.detail) {
                    setError(errJson.detail);
                    setLoading(false);
                    return;
                }
            } catch {
                setEngineMode("local");
            }
            setLoading(false);
        }

        setResult(auditLocally(payload));
        setEngineMode("local");
    }

    const score = result?.risk_score ?? 0;
    const badgeStyle =
        score >= 65
            ? "border-red-500/40 bg-red-500/15 text-red-300"
            : score >= 35
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300";

    return (
        <section className="mx-auto max-w-5xl space-y-6 p-6 text-slate-100">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                    <span className="rounded bg-cyan-500/15 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider text-cyan-300">
                        Bank Compliance & V-CIP Telemetry
                    </span>
                    <h2 className="mt-1 text-2xl font-bold tracking-tight text-white">
                        Video-KYC (V-KYC) Bypass Auditor
                    </h2>
                    <p className="mt-1 text-sm text-slate-400">
                        Audit V-KYC sessions for virtual camera injection, replay frame-drop signatures, A/V sync drift, and IP-to-PIN geolocation mismatches.
                    </p>
                </div>
                <span className="rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
                    Auditor: {engineMode === "backend" ? "FastAPI Live" : "Local Rules"}
                </span>
            </div>

            <div className="flex flex-wrap gap-2">
                {SAMPLE_SESSIONS.map((s) => (
                    <button
                        key={s.label}
                        type="button"
                        onClick={() => applySample(s)}
                        className="rounded-lg border border-slate-700 bg-slate-900/80 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-cyan-500/60 hover:text-cyan-300"
                    >
                        {s.label}
                    </button>
                ))}
            </div>

            <form
                onSubmit={handleAudit}
                className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5"
            >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Session ID
                        </label>
                        <input
                            type="text"
                            value={form.session_id}
                            onChange={(e) => updateField("session_id", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-2">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Camera Device Label (MediaDevices)
                        </label>
                        <input
                            type="text"
                            value={form.camera_device_label}
                            onChange={(e) => updateField("camera_device_label", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div className="sm:col-span-3">
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            User-Agent String
                        </label>
                        <input
                            type="text"
                            value={form.user_agent}
                            onChange={(e) => updateField("user_agent", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Declared PIN Code
                        </label>
                        <input
                            type="text"
                            value={form.declared_pin_code}
                            onChange={(e) => updateField("declared_pin_code", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            IP City / State
                        </label>
                        <input
                            type="text"
                            value={form.ip_city_state}
                            onChange={(e) => updateField("ip_city_state", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            IP-to-GPS Delta (km)
                        </label>
                        <input
                            type="number"
                            min={0}
                            value={form.ip_to_gps_distance_km}
                            onChange={(e) => updateField("ip_to_gps_distance_km", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Frame-Drop Rate (%)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={100}
                            step={0.1}
                            value={form.frame_drop_pct}
                            onChange={(e) => updateField("frame_drop_pct", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            Drop Regularity (0–1)
                        </label>
                        <input
                            type="number"
                            min={0}
                            max={1}
                            step={0.01}
                            value={form.frame_drop_regularity_score}
                            onChange={(e) => updateField("frame_drop_regularity_score", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                    <div>
                        <label className="block text-[11px] font-semibold uppercase text-slate-400">
                            A/V Sync Drift (ms)
                        </label>
                        <input
                            type="number"
                            value={form.av_sync_drift_ms}
                            onChange={(e) => updateField("av_sync_drift_ms", e.target.value)}
                            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-white"
                        />
                    </div>
                </div>

                <div className="flex flex-wrap gap-4 text-xs text-slate-200">
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.vpn_or_proxy_detected)}
                            onChange={(e) => updateField("vpn_or_proxy_detected", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        VPN / Proxy Detected
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.screen_share_or_mirror_active)}
                            onChange={(e) => updateField("screen_share_or_mirror_active", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Screen-Share / Mirroring Active
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                        <input
                            type="checkbox"
                            checked={Boolean(form.liveness_challenge_passed)}
                            onChange={(e) => updateField("liveness_challenge_passed", e.target.checked)}
                            className="h-4 w-4 accent-cyan-400"
                        />
                        Liveness Challenge Passed
                    </label>
                </div>

                {error && <p className="text-sm text-red-400">{error}</p>}

                <div className="flex justify-end">
                    <button
                        type="submit"
                        disabled={loading}
                        className="rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                    >
                        {loading ? "Auditing Session..." : "Audit V-KYC Session"}
                    </button>
                </div>
            </form>

            {result && (
                <div className="space-y-5 rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                        <div>
                            <div className="text-xs uppercase tracking-wider text-slate-400">
                                V-KYC Bypass Risk Score ({result.session_id})
                            </div>
                            <div className="mt-1 flex items-baseline gap-3">
                                <span className="text-4xl font-extrabold text-white">
                                    {result.risk_score}
                                    <span className="text-base font-normal text-slate-500">/100</span>
                                </span>
                                <span
                                    className={`rounded-full border px-3 py-0.5 font-mono text-xs font-semibold uppercase ${badgeStyle}`}
                                >
                                    {result.verdict.replace(/_/g, " ")}
                                </span>
                            </div>
                        </div>
                    </div>

                    <div className="rounded-xl border border-slate-700 bg-slate-950/80 p-4 text-sm text-slate-200">
                        {result.recommendation}
                    </div>

                    {result.flags.length > 0 && (
                        <ul className="space-y-2">
                            {result.flags.map((f) => (
                                <li
                                    key={f.code}
                                    className="rounded-xl border border-slate-800 bg-slate-950/80 p-3.5 text-xs"
                                >
                                    <div className="flex items-center justify-between gap-2">
                                        <span className="font-semibold text-white">{f.title}</span>
                                        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] uppercase text-slate-300">
                                            {f.severity}
                                        </span>
                                    </div>
                                    <p className="mt-1 text-slate-400">{f.detail}</p>
                                </li>
                            ))}
                        </ul>
                    )}

                    <div className="space-y-2 rounded-xl border border-emerald-500/35 bg-emerald-950/15 p-4 text-xs">
                        <div className="font-bold uppercase tracking-wider text-emerald-300">
                            V-CIP Compliance Review Checklist
                        </div>
                        <ul className="list-disc space-y-1 pl-4 text-slate-200">
                            {result.compliance_checklist.map((item, idx) => (
                                <li key={idx}>{item}</li>
                            ))}
                        </ul>
                    </div>
                </div>
            )}
        </section>
    );
}