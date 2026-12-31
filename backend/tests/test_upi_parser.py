import pytest

from app.services.upi_parser import inspect_upi_payload, inspect_upi_uri


def codes(result):
    return [flag["code"] for flag in result["flags"]]


@pytest.mark.parametrize(
    "payload",
    [
        # "ed" inside ahmed/reddy must not read as Enforcement Directorate.
        "upi://pay?pa=ahmed.reddy@okicici&pn=Ahmed Reddy&am=100",
        # "tax" inside taxi must not read as the tax department.
        "upi://pay?pa=taxi.service@paytm&pn=Taxi Service&am=200",
        "upi://pay?pa=sharma.kirana@hdfcbank&pn=Sharma General Store"
        "&mc=5411&cu=INR&tn=Groceries",
        "upi://pay?pa=9876543210@paytm&am=50.50",
    ],
)
def test_ordinary_payees_are_not_flagged(payload):
    result = inspect_upi_payload(payload)
    assert result["risk_score"] == 0
    assert result["risk_band"] == "low"
    assert result["flags"] == []


@pytest.mark.parametrize(
    "amount", ["NaN", "inf", "-500", "0", "1e9", "10.999", "1,000", "abc"]
)
def test_malformed_amounts_are_flagged(amount):
    result = inspect_upi_payload(
        f"upi://pay?pa=shop@okhdfcbank&am={amount}"
    )
    assert "MALFORMED_AMOUNT" in codes(result)


def test_duplicate_parameters_are_flagged():
    result = inspect_upi_payload(
        "upi://pay?pa=good@okicici&pa=evil@paytm&am=10"
    )
    assert "DUPLICATE_PARAMETER" in codes(result)
    assert result["risk_band"] in ("medium", "high", "critical")


def test_non_inr_currency_is_flagged():
    result = inspect_upi_payload(
        "upi://pay?pa=shop@okhdfcbank&am=10&cu=USD"
    )
    assert "NON_INR_CURRENCY" in codes(result)
    assert result["parsed_fields"]["currency"] == "USD"


@pytest.mark.parametrize(
    "payload",
    [
        "upi://pay?pa=a@b@c&am=10",
        "upi://pay?pa=@paytm&am=10",
        "upi://pay?pa=shop@&am=10",
        "upi://pay?am=10",
    ],
)
def test_malformed_vpa_is_flagged(payload):
    assert "INVALID_VPA" in codes(inspect_upi_payload(payload))


def test_real_impersonation_and_lures_still_flag_critical():
    result = inspect_upi_payload(
        "upi://pay?pa=customs.refund.desk@okicici"
        "&pn=India%20Customs%20Refund&am=14999&tn=Claim%20refund&mode=04"
    )
    assert result["risk_band"] == "critical"
    assert "COLLECT_REQUEST" in codes(result)
    assert "AUTHORITY_IMPERSONATION" in codes(result)
    assert "LURE_TRANSACTION_NOTE" in codes(result)


def test_compound_impersonation_tokens_still_flag():
    result = inspect_upi_payload(
        "upi://pay?pa=incometax.refund@paytm&pn=IncomeTax&am=500"
        "&tn=kyc%20update"
    )
    assert "AUTHORITY_IMPERSONATION" in codes(result)
    assert "LURE_TRANSACTION_NOTE" in codes(result)
    assert result["risk_band"] == "critical"


def test_empty_payload_raises():
    with pytest.raises(ValueError):
        inspect_upi_payload("   ")


def test_uri_inspector_keeps_its_distinct_contract():
    result = inspect_upi_uri("upi://collect?pa=refund@paytm&am=15000")
    assert result["action_type"] == "collect"
    assert result["fields"]["pa"] == "refund@paytm"
    assert "UPI_COLLECT_PULL_REQUEST" in codes(result)
    assert result["verdict"] == "dangerous_debit_trap"
