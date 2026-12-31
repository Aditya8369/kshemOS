import re

BC_AGENT_ID_PATTERN = re.compile(r"^[A-Z]{2,5}\d{4,10}$", re.I)

ANOMALOUS_BC_WATCHLIST = {
    "FINO99104": {
        "bank": "Fino Payments Bank",
        "region": "Jamtara / Jharkhand",
        "flag": "Repeated cross-state AePS cash-out complaints linked to cloned fingerprint pads.",
    },
    "AIRP88210": {
        "bank": "Airtel Payments Bank",
        "region": "Mewat / Haryana",
        "flag": "High-velocity round-number micro-ATM withdrawals reported between 23:00 and 04:00 IST.",
    },
    "IPPB77402": {
        "bank": "India Post Payments Bank",
        "region": "Deoghar / Jharkhand",
        "flag": "Multiple failed biometric retries followed by sudden INR 10,000 cap withdrawals.",
    },
}

UIDAI_BIOMETRIC_LOCK_GUIDE = {
    "portal_url": "https://myaadhaar.uidai.gov.in",
    "m_aadhaar_android": "https://play.google.com/store/apps/details?id=in.gov.uidai.mAadhaarPlus",
    "m_aadhaar_ios": "https://apps.apple.com/in/app/maadhaar/id1435469474",
    "sms_short_code": "1947",
    "sms_steps": [
        "Step 1: Send SMS `GETOTP <Last 4 digits of Aadhaar>` to `1947` from your registered mobile number.",
        "Step 2: Send SMS `LOCKUID <Last 4 digits of Aadhaar> <6-digit OTP>` to `1947` to lock your biometrics.",
        "Step 3: Whenever you genuinely need AePS/e-KYC, temporarily unlock via the mAadhaar app or myAadhaar portal (auto-relocks after ~10 minutes).",
    ],
    "portal_steps": [
        "Visit myaadhaar.uidai.gov.in and log in using your registered mobile OTP.",
        "Select 'Lock/Unlock Biometrics' on the dashboard.",
        "Review the disclaimer and confirm to lock Fingerprint, Iris, and Face authentication against unauthorized AePS debits.",
    ],
    "emergency_actions": [
        "Dial 1930 immediately or report on cybercrime.gov.in within the golden hour.",
        "Ask your bank branch to disable AePS / Micro-ATM debit channel temporarily on your account.",
        "Preserve the SMS alert containing the BC Agent ID, RRN/STAN, timestamp, and device/terminal ID.",
    ],
}


def analyze_aeps_transaction(
    rrn: str = "",
    bc_agent_id: str = "",
    terminal_location: str = "",
    customer_home_state: str = "",
    amount_inr: float = 0.0,
    txn_hour_ist: int = 12,
    failed_biometric_attempts: int = 0,
    liveness_check_passed: bool = True,
    spoof_score_pct: float = 0.0,
    device_type: str = "L1_RD_REGISTERED",
    customer_present_at_terminal: bool = False,
) -> dict:
    clean_bc = (bc_agent_id or "").strip().upper()
    clean_rrn = (rrn or "").strip().upper()
    clean_loc = (terminal_location or "").strip()
    clean_home = (customer_home_state or "").strip()

    if not clean_bc and amount_inr <= 0:
        raise ValueError("Provide a BC Agent ID or AePS transaction amount to analyze.")

    risk_score = 0
    flags = []

    if clean_bc in ANOMALOUS_BC_WATCHLIST:
        meta = ANOMALOUS_BC_WATCHLIST[clean_bc]
        risk_score += 45
        flags.append(
            {
                "code": "WATCHLIST_BC_AGENT_HIT",
                "severity": "critical",
                "title": f"Flagged Micro-ATM BC Agent ({clean_bc})",
                "detail": f"{meta['bank']} ({meta['region']}) — {meta['flag']}",
            }
        )
    elif clean_bc and not BC_AGENT_ID_PATTERN.match(clean_bc):
        risk_score += 18
        flags.append(
            {
                "code": "MALFORMED_BC_AGENT_ID",
                "severity": "medium",
                "title": f"Non-Standard BC Agent Identifier ({clean_bc})",
                "detail": "Identifier does not match common bank Business Correspondent code formats.",
            }
        )

    if not liveness_check_passed:
        risk_score += 40
        flags.append(
            {
                "code": "BIOMETRIC_LIVENESS_FAILED",
                "severity": "critical",
                "title": "Biometric Liveness Verification Failed",
                "detail": "Sensor did not confirm live finger pulse/texture — strong indicator of a cloned silicone or latent print overlay.",
            }
        )

    if spoof_score_pct >= 65.0:
        risk_score += 35
        flags.append(
            {
                "code": "HIGH_SILICONE_SPOOF_SCORE",
                "severity": "critical",
                "title": f"Elevated Fingerprint Spoof Probability ({spoof_score_pct:.1f}%)",
                "detail": "Ridge uniformity / moisture signature matches synthetic silicone or latex mold patterns.",
            }
        )
    elif spoof_score_pct >= 35.0:
        risk_score += 18
        flags.append(
            {
                "code": "MODERATE_BIOMETRIC_ANOMALY",
                "severity": "medium",
                "title": f"Moderate Biometric Sensor Anomaly ({spoof_score_pct:.1f}%)",
                "detail": "Manual review of RD service logs and terminal CCTV is recommended.",
            }
        )

    if device_type.upper() == "L0_LEGACY_UNREGISTERED":
        risk_score += 22
        flags.append(
            {
                "code": "LEGACY_L0_BIOMETRIC_DEVICE",
                "severity": "high",
                "title": "Legacy L0 / Unregistered Biometric Capture Device",
                "detail": "L0 devices lack hardware-level TEE encryption and are more vulnerable to replay or injection attacks than L1 RD devices.",
            }
        )

    if failed_biometric_attempts >= 3:
        risk_score += 25
        flags.append(
            {
                "code": "REPEATED_BIOMETRIC_RETRIES",
                "severity": "high",
                "title": f"{failed_biometric_attempts} Consecutive Failed Biometric Attempts",
                "detail": "Multiple retries prior to a successful withdrawal typically indicate repeated pressing of a synthetic fingerprint mold.",
            }
        )

    if clean_loc and clean_home and clean_home.lower() not in clean_loc.lower():
        if not customer_present_at_terminal:
            risk_score += 30
            flags.append(
                {
                    "code": "CROSS_STATE_REMOTE_CASHOUT",
                    "severity": "critical",
                    "title": f"Cross-State AePS Withdrawal ({clean_home} → {clean_loc})",
                    "detail": "Account holder reports not being present at the remote micro-ATM terminal.",
                }
            )

    if amount_inr >= 9500 and amount_inr <= 10000:
        risk_score += 15
        flags.append(
            {
                "code": "MAX_CAP_AEPS_WITHDRAWAL",
                "severity": "medium",
                "title": f"Near-Cap Single AePS Withdrawal (INR {amount_inr:,.2f})",
                "detail": "Fraudsters routinely drain the maximum standard per-transaction AePS limit (INR 10,000) in a single hit.",
            }
        )

    if txn_hour_ist >= 22 or txn_hour_ist < 6:
        risk_score += 18
        flags.append(
            {
                "code": "OFF_HOURS_MICRO_ATM_TXN",
                "severity": "high",
                "title": f"Off-Hours Withdrawal ({txn_hour_ist:02d}:00 IST)",
                "detail": "Micro-ATM BC cash withdrawals during late-night hours are anomalous for standard rural/retail banking.",
            }
        )

    clamped_score = min(100, risk_score)
    if clamped_score >= 65:
        risk_band = "critical"
        verdict = "unauthorized_aeps_cashout_suspected"
        recommendation = (
            "Lock Aadhaar biometrics immediately via myAadhaar / SMS 1947, disable AePS channel at your bank, "
            "and report the RRN + BC Agent ID on 1930 / cybercrime.gov.in."
        )
    elif clamped_score >= 35:
        risk_band = "high"
        verdict = "anomalous_bc_transaction"
        recommendation = (
            "Verify transaction presence with the account holder and consider temporarily locking Aadhaar biometrics."
        )
    else:
        risk_band = "low"
        verdict = "standard_aeps_profile"
        recommendation = (
            "No severe biometric spoof or remote BC anomalies detected. Keep Aadhaar biometrics locked when not actively needed."
        )

    return {
        "rrn": clean_rrn or "N/A",
        "bc_agent_id": clean_bc or "UNKNOWN",
        "amount_inr": round(max(0.0, float(amount_inr)), 2),
        "risk_score": clamped_score,
        "risk_band": risk_band,
        "verdict": verdict,
        "recommendation": recommendation,
        "flags": flags,
        "lock_guide": UIDAI_BIOMETRIC_LOCK_GUIDE,
    }