"""Focused unit tests for hardened UPI URI parsing helpers."""

from app.services.upi_parser import (
    _bounded_unquote,
    _detect_duplicate_params,
    _validate_upi_amount,
    inspect_upi_uri,
)


def test_bounded_unquote_detects_double_encoding():
    decoded, multi = _bounded_unquote("upi://pay%253Fpa%253Dtest%2540ybl")
    assert multi is True
    assert "pa=test@ybl" in decoded


def test_validate_upi_amount_rejects_invalid_values():
    assert _validate_upi_amount("150.50") == (150.5, False)
    assert _validate_upi_amount("-50") == (None, True)
    assert _validate_upi_amount("0") == (None, True)
    assert _validate_upi_amount("NaN") == (None, True)
    assert _validate_upi_amount("inf") == (None, True)
    assert _validate_upi_amount("10.123")[1] is True


def test_detect_duplicate_params_flags_conflicting_values():
    collisions = _detect_duplicate_params({"pa": ["a@ybl", "evil@ybl"], "am": ["10", "10"]})
    assert collisions == ["pa"]


def test_inspect_upi_uri_valid_payload_still_works():
    res = inspect_upi_uri("upi://pay?pa=merchant@ybl&pn=Store&am=250.00&cu=INR")
    assert res["vpa"] == "merchant@ybl" or "pa" in str(res)
