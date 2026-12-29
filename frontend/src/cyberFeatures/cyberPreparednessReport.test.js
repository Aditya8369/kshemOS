import test from 'node:test';
import assert from 'node:assert/strict';

import {
  evaluateCalibratedPreparedness,
  generatePreparednessReport,
} from './cyberPreparednessReport.js';

test('evaluateCalibratedPreparedness prioritizes critical MFA and SIM-lock gaps', () => {
  const res = evaluateCalibratedPreparedness({
    mfa_readiness: false,
    sim_lock_status: false,
    upi_banking_hygiene: true,
    device_permissions: true,
  });
  assert.equal(res.readiness_score, 45);
  assert.equal(res.risk_score, 55);
  assert.equal(res.risk_band, 'high');
  assert.deepEqual(
    res.remediation_plan.map((item) => item.pillar),
    ['mfa_readiness', 'sim_lock_status']
  );
  assert.equal(res.remediation_plan[0].priority, 'critical');
});

test('evaluateCalibratedPreparedness rejects non-boolean values and keeps legacy export', () => {
  assert.throws(() => evaluateCalibratedPreparedness({ mfa_readiness: 'yes' }), /boolean/);
  const legacy = generatePreparednessReport();
  assert.equal(typeof legacy.risk_score, 'number');
});
