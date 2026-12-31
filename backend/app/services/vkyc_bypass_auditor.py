import re

VIRTUAL_CAMERA_SIGNATURES = [
    "obs virtual camera",
    "obs-camera",
    "obsbot",
    "manycam",
    "snap camera",
    "droidcam",
    "iriun webcam",
    "epoccam",
    "camo",
    "splitcam",
    "youcam",
    "xsplit vcam",
    "v4l2loopback",
    "virtualbox",
    "vmware",
    "fake webcam",
    "avatarify",
    "deepfacelive",
    "deep-live-cam",
    "mmhmm",
    "ndi virtual",
    "altercam",
]

EMULATOR_UA_SIGNATURES = [
    "bluestacks",
    "noxplayer",
    "ldplayer",
    "genymotion",
    "android sdk built for x86",
    "headlesschrome",
    "puppeteer",
    "playwright",
    "selenium",
]

PIN_TO_STATE_PREFIX = {
    "11": "Delhi",
    "12": "Haryana",
    "13": "Haryana",
    "14": "Punjab",
    "15": "Punjab",
    "16": "Chandigarh",
    "20": "Uttar Pradesh",
    "22": "Uttar Pradesh",
    "30": "Rajasthan",
    "38": "Gujarat",
    "39": "Gujarat",
    "40": "Maharashtra",
    "41": "Maharashtra",
    "42": "Maharashtra",
    "43": "Maharashtra",
    "44": "Maharashtra",
    "50": "Telangana",
    "51": "Andhra Pradesh",
    "52": "Andhra Pradesh",
    "56": "Karnataka",
    "57": "Karnataka",
    "60": "Tamil Nadu",
    "62": "Tamil Nadu",
    "68": "Kerala",
    "70": "West Bengal",
    "75": "Odisha",
    "80": "Bihar",
    "83": "Jharkhand",
}

VKYC_COMPLIANCE_CHECKLIST = [
    "Verify physical live movement (random head turn + spoken OTP/digits) under RBI Master Direction on KYC (V-CIP) norms.",
    "Reject sessions enumerating virtual camera drivers (OBS, ManyCam, DroidCam, v4l2loopback, DeepFaceLive) or headless browsers.",
    "Cross-check GPS coordinates, IP geolocation, and declared Aadhaar/address PIN code; reject active VPN/proxy exit nodes outside India.",
    "Inspect audio-video lip-sync drift and frame-drop regularity for pre-recorded video replay or screen-injection artifacts.",
    "Retain audit logs, IP/GPS telemetry, and session hashes for concurrent audit review prior to activating full debit/credit limits.",
]


def _match_signatures(text: str, signatures: list[str]) -> list[str]:
    lower = (text or "").lower()
    return sorted({sig for sig in signatures if sig in lower})


def _infer_state_from_pin(pin_code: str) -> str | None:
    digits = re.sub(r"\D", "", pin_code or "")
    if len(digits) == 6 and digits[:2] in PIN_TO_STATE_PREFIX:
        return PIN_TO_STATE_PREFIX[digits[:2]]
    return None


def audit_vkyc_session(
    session_id: str = "",
    camera_device_label: str = "",
    user_agent: str = "",
    declared_pin_code: str = "",
    ip_city_state: str = "",
    gps_country: str = "IN",
    ip_to_gps_distance_km: float = 0.0,
    vpn_or_proxy_detected: bool = False,
    frame_drop_pct: float = 0.0,
    frame_drop_regularity_score: float = 0.0,
    av_sync_drift_ms: float = 0.0,
    liveness_challenge_passed: bool = True,
    screen_share_or_mirror_active: bool = False,
) -> dict:
    clean_session = (session_id or "VKYC-UNSPECIFIED").strip().upper()
    clean_camera = (camera_device_label or "").strip()
    clean_ua = (user_agent or "").strip()
    clean_pin = re.sub(r"\D", "", declared_pin_code or "")
    clean_ip_loc = (ip_city_state or "").strip()
    clean_country = (gps_country or "IN").strip().upper()

    if not clean_camera and not clean_pin and not clean_ip_loc and not clean_ua:
        raise ValueError(
            "Provide at least a camera device label, user agent, declared PIN code, or IP geolocation to audit."
        )

    risk_score = 0
    flags = []

    virtual_cam_hits = _match_signatures(clean_camera, VIRTUAL_CAMERA_SIGNATURES)
    if virtual_cam_hits:
        risk_score += 55
        flags.append(
            {
                "code": "VIRTUAL_CAMERA_DRIVER_DETECTED",
                "severity": "critical",
                "title": f"Virtual Camera / Injection Driver ({', '.join(virtual_cam_hits)})",
                "detail": "Video stream originates from a software virtual camera rather than a hardware mobile/laptop sensor — typical of deepfake or pre-recorded replay injection.",
            }
        )

    emulator_hits = _match_signatures(f"{clean_ua} {clean_camera}", EMULATOR_UA_SIGNATURES)
    if emulator_hits:
        risk_score += 36
        flags.append(
            {
                "code": "EMULATOR_OR_AUTOMATION_CLIENT",
                "severity": "critical",
                "title": f"Emulator / Headless Automation Detected ({', '.join(emulator_hits)})",
                "detail": "Session ran inside an emulator or automated browser environment inconsistent with genuine customer V-KYC.",
            }
        )

    if screen_share_or_mirror_active:
        risk_score += 30
        flags.append(
            {
                "code": "SCREEN_SHARE_ACTIVE_DURING_VKYC",
                "severity": "critical",
                "title": "Screen-Sharing / Remote Mirroring Active",
                "detail": "Active remote-control or display-mirroring during V-CIP indicates mule onboarding coercion or third-party takeover.",
            }
        )

    if not liveness_challenge_passed:
        risk_score += 42
        flags.append(
            {
                "code": "LIVENESS_CHALLENGE_FAILED",
                "severity": "critical",
                "title": "Randomized Liveness Challenge Failed",
                "detail": "Applicant failed randomized head-turn, blink, or spoken-digit verification.",
            }
        )

    if clean_country and clean_country != "IN":
        risk_score += 45
        flags.append(
            {
                "code": "NON_INDIA_GPS_COUNTRY",
                "severity": "critical",
                "title": f"GPS Origin Outside India ({clean_country})",
                "detail": "RBI V-CIP guidelines require the customer to be physically located in India during Video-KYC.",
            }
        )

    if vpn_or_proxy_detected:
        risk_score += 30
        flags.append(
            {
                "code": "VPN_OR_PROXY_EXIT_NODE",
                "severity": "high",
                "title": "Active VPN / Proxy / Datacenter IP Detected",
                "detail": "Obscured network origin prevents reliable IP-to-GPS presence verification.",
            }
        )

    if ip_to_gps_distance_km >= 300:
        risk_score += 34
        flags.append(
            {
                "code": "SEVERE_IP_GPS_DELTA",
                "severity": "critical",
                "title": f"Large IP-to-GPS Geolocation Delta ({ip_to_gps_distance_km:,.0f} km)",
                "detail": "Reported GPS location deviates substantially from the observed IP exit geolocation.",
            }
        )
    elif ip_to_gps_distance_km >= 100:
        risk_score += 18
        flags.append(
            {
                "code": "MODERATE_IP_GPS_DELTA",
                "severity": "medium",
                "title": f"Moderate IP-to-GPS Geolocation Delta ({ip_to_gps_distance_km:,.0f} km)",
                "detail": "Carrier NAT can occasionally cause regional drift; verify tower/GPS consistency manually.",
            }
        )

    inferred_state = _infer_state_from_pin(clean_pin)
    if inferred_state and clean_ip_loc and inferred_state.lower() not in clean_ip_loc.lower():
        risk_score += 22
        flags.append(
            {
                "code": "PIN_TO_IP_STATE_MISMATCH",
                "severity": "high",
                "title": f"Declared PIN State ({inferred_state}) ≠ IP Location ({clean_ip_loc})",
                "detail": f"PIN code {clean_pin} maps to {inferred_state}, which does not match IP geolocation '{clean_ip_loc}'.",
            }
        )

    if frame_drop_regularity_score >= 0.70:
        risk_score += 28
        flags.append(
            {
                "code": "PERIODIC_FRAME_DROP_REPLAY_SIGNATURE",
                "severity": "high",
                "title": f"Periodic Frame-Drop Regularity ({frame_drop_regularity_score:.2f})",
                "detail": "Highly uniform frame-drop intervals are characteristic of looped video files or virtual-camera capture buffers.",
            }
        )

    if frame_drop_pct >= 18.0:
        risk_score += 14
        flags.append(
            {
                "code": "HIGH_FRAME_DROP_RATE",
                "severity": "medium",
                "title": f"Elevated Frame-Drop Rate ({frame_drop_pct:.1f}%)",
                "detail": "Significant packet/frame loss degrades deepfake and liveness inspection confidence.",
            }
        )

    if abs(av_sync_drift_ms) >= 250.0:
        risk_score += 24
        flags.append(
            {
                "code": "AUDIO_VIDEO_SYNC_DRIFT",
                "severity": "high",
                "title": f"Audio-Video Lip-Sync Drift ({av_sync_drift_ms:,.0f} ms)",
                "detail": "Substantial A/V offset can indicate real-time voice cloning or dubbed video replay.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        verdict = "reject_vkyc_bypass_suspected"
        recommendation = (
            "REJECT / HOLD ACCOUNT ACTIVATION. High-confidence virtual camera injection, replay, or geolocation bypass "
            "detected. Route to enhanced due diligence (in-branch KYC) and preserve session telemetry for compliance audit."
        )
    elif clamped_score >= 35:
        risk_band = "high"
        verdict = "manual_compliance_review_required"
        recommendation = (
            "Place V-KYC session in concurrent-audit review queue. Re-run live session from a standard mobile browser "
            "with VPN disabled before enabling full transaction limits."
        )
    else:
        risk_band = "low"
        verdict = "session_telemetry_normal"
        recommendation = (
            "No overt virtual-camera, replay, or geolocation bypass markers detected. Complete standard document & face-match checks."
        )

    return {
        "session_id": clean_session,
        "declared_pin_code": clean_pin or None,
        "inferred_pin_state": inferred_state,
        "ip_city_state": clean_ip_loc or None,
        "gps_country": clean_country,
        "ip_to_gps_distance_km": round(max(0.0, float(ip_to_gps_distance_km)), 1),
        "virtual_camera_hits": virtual_cam_hits,
        "emulator_hits": emulator_hits,
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "compliance_checklist": VKYC_COMPLIANCE_CHECKLIST,
    }