import test from 'node:test';
import assert from 'node:assert/strict';

import {
  HONEYPOT_SCENARIOS,
  PRESSURE_LEVELS,
  createLocalSession,
  stepLocalSession,
  buildLocalDebrief,
  extractIocsLocally,
  classifyScammerTacticsLocally,
} from './honeypotSimulatorStore.js';

test('HONEYPOT_SCENARIOS provides all 4 core Indian cyber-fraud playbooks', () => {
  const ids = new Set(HONEYPOT_SCENARIOS.map((s) => s.scenario_id));
  assert.ok(ids.has('digital_arrest'));
  assert.ok(ids.has('bank_kyc'));
  assert.ok(ids.has('courier_parcel'));
  assert.ok(ids.has('prepaid_task'));
  assert.deepEqual(PRESSURE_LEVELS, ['Low', 'Urgency', 'Legal Threat', 'Isolation Demand']);
});

test('stepLocalSession escalates pressure, catches high-risk mistakes, and rewards safe deflections', () => {
  let session = createLocalSession('digital_arrest');
  assert.equal(session.pressure_level, 'Low');
  assert.equal(session.resilience_score, 70);
  assert.ok(session.messages[0].tactics.length >= 1);

  // Mistake turn: sharing Aadhaar PII
  session = stepLocalSession(session, 'My Aadhaar number is 9988-7766-5544.');
  assert.equal(session.pressure_level, 'Urgency');
  assert.equal(session.mistakes.length, 1);
  assert.equal(session.mistakes[0].mistake_type, 'shared_identity_pii');
  assert.ok(session.resilience_score < 70);

  // Safe deflection turn: refusing payment and dialing 1930
  const scoreBeforeDeflection = session.resilience_score;
  session = stepLocalSession(
    session,
    'I refuse to share any OTP or pay money. I am hanging up and calling 1930.',
    { endSession: true }
  );
  assert.equal(session.status, 'completed');
  assert.ok(session.safe_deflections.length >= 2);
  assert.ok(session.resilience_score > scoreBeforeDeflection);

  const debrief = buildLocalDebrief(session);
  assert.equal(debrief.mistakes.length, 1);
  assert.equal(debrief.turning_points.length, 2);
  assert.ok(debrief.extracted_iocs.length >= 1);
  assert.ok(debrief.fraud_graph_payload.ring_id);
});

test('extractIocsLocally extracts UPI VPAs, phishing URLs, and phones while whitelisting .gov.in', () => {
  const text =
    'Send Rs 1999 to sbi.kyc.fee@ybl or open https://sbi-kyc-reactivate.top/login and call +91-9988776655. Never visit https://cybercrime.gov.in.';
  const iocs = extractIocsLocally(text);
  const values = new Set(iocs.map((i) => i.value));
  assert.ok(values.has('sbi.kyc.fee@ybl'));
  assert.ok(values.has('https://sbi-kyc-reactivate.top/login'));
  assert.ok(values.has('+91-9988776655'));
  assert.ok(!values.has('https://cybercrime.gov.in'));

  const tactics = classifyScammerTacticsLocally('Stay on video call, do not tell family, transfer OTP now!');
  assert.ok(tactics.some((t) => t.tactic === 'Secrecy/Isolation'));
  assert.ok(tactics.some((t) => t.tactic === 'Credential & Payment Harvesting'));
});
