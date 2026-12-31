"""Focused unit tests for entity_normalizer phone/account/domain edge cases."""

from app.services.entity_normalizer import (
    canonicalize_account,
    canonicalize_domain,
    canonicalize_phone,
    extract_canonical_entities,
)


def test_extracts_international_and_indian_phones_from_notes():
    entities = extract_canonical_entities(
        {"notes": "Caller used +44 7911123456 and +1 4155550100 plus 9876543210."}
    )
    assert "+447911123456" in entities["phones"]
    assert "+14155550100" in entities["phones"]
    assert "+919876543210" in entities["phones"]


def test_rejects_12_digit_indian_phone_as_bank_account():
    assert canonicalize_account("919876543210") is None
    assert canonicalize_account("123456789012") == "123456789012"


def test_canonicalize_domain_strips_trailing_dot_and_www():
    assert canonicalize_domain("Example.COM./login") == "example.com"
    assert canonicalize_domain("https://www.test.example.io./") == "test.example.io"


def test_non_string_inputs_do_not_raise():
    assert canonicalize_phone(None) is None
    assert canonicalize_account(12345) is None
    assert canonicalize_domain(None) is None
    entities = extract_canonical_entities({"phones": [None, 999], "accounts": [None], "notes": None})
    assert entities["phones"] == []
    assert entities["accounts"] == []
