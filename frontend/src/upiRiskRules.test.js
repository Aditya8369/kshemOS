import test from "node:test";
import assert from "node:assert/strict";
import { inspectUpiPayloadLocally } from "./upiRiskRules.js";

test("flags impersonated customs refund collect QR as critical risk", () => {
    const result = inspectUpiPayloadLocally(
        "upi://pay?pa=customs.refund.desk@okicici&pn=India%20Customs%20Refund&am=14999&tn=Claim%20refund&mode=04"
    );
    assert.ok(result.risk_score >= 70);
    assert.equal(result.risk_band, "critical");
    assert.ok(result.flags.some((f) => f.code === "COLLECT_REQUEST"));
    assert.ok(result.flags.some((f) => f.code === "AUTHORITY_IMPERSONATION"));
    assert.ok(result.flags.some((f) => f.code === "LURE_TRANSACTION_NOTE"));
});

test("scores benign merchant QR with valid MCC as low risk", () => {
    const result = inspectUpiPayloadLocally(
        "upi://pay?pa=sharma.kirana@hdfcbank&pn=Sharma%20General%20Store&mc=5411&cu=INR&tn=Groceries"
    );
    assert.equal(result.risk_score, 0);
    assert.equal(result.risk_band, "low");
    assert.equal(result.flags.length, 0);
});

test("throws on empty payload", () => {
    assert.throws(() => inspectUpiPayloadLocally("   "), /Payload cannot be empty/);
});
test("does not flag ordinary payees containing ed/tax substrings", () => {
    for (const payload of [
        "upi://pay?pa=ahmed.reddy@okicici&pn=Ahmed%20Reddy&am=100",
        "upi://pay?pa=taxi.service@paytm&pn=Taxi%20Service&am=200",
    ]) {
        const result = inspectUpiPayloadLocally(payload);
        assert.equal(result.risk_score, 0);
        assert.equal(result.flags.length, 0);
    }
});

test("flags malformed amounts, duplicate params and non-INR currency", () => {
    const malformed = inspectUpiPayloadLocally(
        "upi://pay?pa=shop@okhdfcbank&am=NaN"
    );
    assert.ok(malformed.flags.some((f) => f.code === "MALFORMED_AMOUNT"));

    const duplicate = inspectUpiPayloadLocally(
        "upi://pay?pa=good@okicici&pa=evil@paytm&am=10"
    );
    assert.ok(duplicate.flags.some((f) => f.code === "DUPLICATE_PARAMETER"));

    const currency = inspectUpiPayloadLocally(
        "upi://pay?pa=shop@okhdfcbank&am=10.999&cu=USD"
    );
    assert.ok(currency.flags.some((f) => f.code === "NON_INR_CURRENCY"));
    assert.ok(currency.flags.some((f) => f.code === "MALFORMED_AMOUNT"));
});
