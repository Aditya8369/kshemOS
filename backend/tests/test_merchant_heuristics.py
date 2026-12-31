"""Focused unit tests for GSTIN mod-36 validation, price guards, and email-domain matching."""

import math

from app.services.merchant_heuristics import (
    _compute_gstin_check_digit,
    _email_matches_store_domain,
    _safe_non_negative_price,
    _validate_gstin_syntax,
)


def test_gstin_mod36_and_state_code_validation():
    prefix = "27AAPFU0939F1Z"
    valid_gstin = prefix + _compute_gstin_check_digit(prefix)
    res = _validate_gstin_syntax(valid_gstin)
    assert res["is_valid"] is True
    assert res["state_code_valid"] is True
    assert res["checksum_valid"] is True

    bad_state = "96AAPFU0939F1Z" + _compute_gstin_check_digit("96AAPFU0939F1Z")
    assert _validate_gstin_syntax(bad_state)["state_code_valid"] is False
    assert _validate_gstin_syntax(bad_state)["is_valid"] is False

    wrong_check = prefix + ("0" if valid_gstin[-1] != "0" else "1")
    assert _validate_gstin_syntax(wrong_check)["checksum_valid"] is False
    assert _validate_gstin_syntax(wrong_check)["is_valid"] is False


def test_safe_price_guards_reject_non_finite_and_negative():
    assert _safe_non_negative_price(499.0) == (499.0, True)
    assert _safe_non_negative_price(-10.0) == (0.0, False)
    assert _safe_non_negative_price(math.nan) == (0.0, False)
    assert _safe_non_negative_price(math.inf) == (0.0, False)


def test_email_domain_consistency_check():
    assert _email_matches_store_domain("support@shop.example.com", "https://www.shop.example.com/sale") is True
    assert _email_matches_store_domain("support@other.org", "https://shop.example.com") is False
    assert _email_matches_store_domain("seller@gmail.com", "https://shop.example.com") is False
