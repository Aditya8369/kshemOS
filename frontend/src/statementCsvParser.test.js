import test from 'node:test';
import assert from 'node:assert/strict';
import { SAMPLE_STATEMENT_CSV, scanStatementCsvLocally } from './statementCsvParser.js';

const scan = csvText => scanStatementCsvLocally({ csvText });

test('quoted headers and grouped amounts preserve the full statement report', () => {
    const csv = SAMPLE_STATEMENT_CSV.replace('amount', '"amount"')
        .replace('49000', '"49,000"').replaceAll('\n', '\r\n');
    const original = scan(SAMPLE_STATEMENT_CSV);
    assert.equal(original.total_transactions, 8);
    assert.deepEqual(scan(csv), original);
});

test('quoted counterparties keep commas, line breaks and escaped quotes', () => {
    const csv = SAMPLE_STATEMENT_CSV.replace('VICTIM-01', '"Vendor, ""ABC""\nLtd"');
    const report = scan(csv);
    assert.equal(report.total_transactions, 8);
    assert.equal(report.ranked_accounts[0].rapid_passthroughs[0].sender, 'Vendor, "ABC"\nLtd');
});

test('an unfinished quoted field cannot silently drop the rest of the statement', () => {
    assert.throws(() => scan(SAMPLE_STATEMENT_CSV.replace('49000', '"49,000')), /unclosed/i);
});
