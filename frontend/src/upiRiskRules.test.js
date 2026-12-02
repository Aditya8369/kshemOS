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