from app.services.scam_campaigns import (
    extract_indicators,
    _text_similarity,
    _score_pair,
    _edge_id,
)


def test_extracts_normalized_domain():
    result = extract_indicators({
        "description": "Visit HTTPS://WWW.Example.com/login",
        "title": "",
        "linked_account": None,
    })
    assert "example.com" in result["domain"]


def test_extracts_phone_number():
    result = extract_indicators({
        "description": "Call +91 98765 43210",
        "title": "",
    })
    assert "919876543210" in result["phone"]


def test_extracts_upi_identifier():
    result = extract_indicators({
        "description": "Payment sent to UPI: fraudster@bank",
        "title": "",
    })
    assert "fraudster@bank" in result["payment_id"]


def test_text_similarity_is_jaccard():
    assert _text_similarity("bank transfer", "bank call") == 1 / 3


def test_empty_text_similarity_is_zero():
    assert _text_similarity("", "bank transfer") == 0


def test_same_indicators_produce_candidate():
    left = {
        "id": "INC-1",
        "description": "Payment fraud",
        "_indicators": {"domain": {"example.com"}},
    }
    right = {
        "id": "INC-2",
        "description": "Payment fraud",
        "_indicators": {"domain": {"example.com"}},
    }
    result = _score_pair(left, right, {
        "minimum_confidence": 0.35,
        "minimum_shared_indicators": 1,
    })
    assert result is not None
    assert result["confidence"] > 0


def test_unrelated_incidents_do_not_match():
    left = {
        "id": "INC-1",
        "description": "Bank fraud",
        "_indicators": {"domain": {"one.example"}},
    }
    right = {
        "id": "INC-2",
        "description": "Parcel delivery",
        "_indicators": {"domain": {"two.example"}},
    }
    assert _score_pair(left, right, {
        "minimum_confidence": 0.35,
        "minimum_shared_indicators": 1,
    }) is None


def test_edge_id_is_order_independent():
    assert _edge_id("INC-1", "INC-2") == _edge_id("INC-2", "INC-1")
