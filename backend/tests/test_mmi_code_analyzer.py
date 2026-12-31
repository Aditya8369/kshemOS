"""Focused unit tests for MMI code normalization, embedded extraction, and GSM segments."""

from app.services.mmi_code_analyzer import (
    analyze_mmi_dialer_string,
    extract_embedded_mmi_codes,
)


def test_encoded_tel_uri_is_normalized_and_flagged():
    res = analyze_mmi_dialer_string("tel:%2A%2A21%2A9876543210%23")
    assert res["verdict"] == "dangerous_call_forwarding_hijack"
    assert res["extracted_target_number"] == "9876543210"
    assert res["target_classification"] == "indian_mobile"


def test_embedded_mmi_code_inside_message_is_detected():
    codes = extract_embedded_mmi_codes("Urgent: dial *401*9876543210# to verify parcel")
    assert codes == ["*401*9876543210#"]
    res = analyze_mmi_dialer_string("Urgent: dial *401*9876543210# to verify parcel")
    assert res["verdict"] == "dangerous_call_forwarding_hijack"


def test_gsm_service_code_and_timeout_segments_are_parsed():
    res = analyze_mmi_dialer_string("**61*9876543210*11*15#")
    assert res["verdict"] == "dangerous_call_forwarding_hijack"
    assert res["extracted_target_number"] == "9876543210"


def test_safe_inspection_codes_remain_safe():
    res = analyze_mmi_dialer_string("##002#")
    assert res["risk_level"] == "safe"
    assert res["risk_score"] == 0
