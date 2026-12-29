import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  formatReportReceiptText,
  getReportReceiptFilename,
} from './reportReceiptFormatter.js';

describe('reportReceiptFormatter', () => {
  it('formats full report receipt including acknowledgement and draft FIR', () => {
    const text = formatReportReceiptText(
      {
        report_id: 'RPT-1042',
        incident_id: 'INC-0099',
        status: 'received',
        submitted_at: '2026-12-28T10:00:00.000Z',
        acknowledgement: 'Your complaint has been logged.',
        draft_fir: 'To the SHO, I received a suspicious call.',
      },
      { region: 'East Zone', category: 'scam_call' }
    );

    assert.match(text, /Report ID: RPT-1042/);
    assert.match(text, /Incident ID: INC-0099/);
    assert.match(text, /Region: East Zone/);
    assert.match(text, /Category: scam_call/);
    assert.match(text, /Status: received/);
    assert.match(text, /Your complaint has been logged\./);
    assert.match(text, /To the SHO, I received a suspicious call\./);
    assert.match(text, /1930/);
  });

  it('handles missing optional fields cleanly', () => {
    assert.equal(formatReportReceiptText(null), '');
    const minimal = formatReportReceiptText({ report_id: 'RPT-1' });
    assert.match(minimal, /Report ID: RPT-1/);
    assert.doesNotMatch(minimal, /Draft FIR Statement/);
  });

  it('builds a safe .txt filename', () => {
    assert.equal(getReportReceiptFilename('RPT-1042'), 'kshemos-report-RPT-1042.txt');
    assert.equal(getReportReceiptFilename('RPT/10 42'), 'kshemos-report-RPT-10-42.txt');
    assert.equal(getReportReceiptFilename(''), 'kshemos-report-report.txt');
  });
});
