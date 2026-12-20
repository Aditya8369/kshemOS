import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (name) => readFileSync(join(here, name), 'utf8');

test('lookupFraudRing sends the analyst bearer token (no unauthenticated fetch)', () => {
  const api = read('api.js').replace(/\r\n/g, '\n');
  const fn = api.slice(api.indexOf('export async function lookupFraudRing'));
  const body = fn.slice(0, fn.indexOf('\n}\n') + 3);

  assert.match(body, /analystToken/, 'must accept an analyst token');
  assert.doesNotMatch(body, /await fetch\(/, 'must not fetch directly without auth headers');
  assert.match(body, /graphReviewRequest\(/, 'must route through the authenticated helper');
});

test('Officer Command Center passes its analyst token to the ring lookup', () => {
  const occ = read('components/OfficerCommandCenter.jsx');
  assert.match(occ, /lookupFraudRing\(target,\s*analystToken\)/);
});

test('IncidentDetail does not fire an unauthenticated ring lookup', () => {
  const detail = read('components/incidentDashboard/IncidentDetail.jsx');
  assert.match(detail, /lookupFraudRing\(incident\.linked_account,\s*analystToken\)/);
  assert.match(detail, /\.catch\(/, 'lookup failures must be handled, not unhandled rejections');
  assert.match(detail, /\[incident\.linked_account,\s*analystToken\]/, 'token changes must re-run lookup');

  const dashboard = read('components/IncidentDashboardView.jsx');
  assert.match(dashboard, /analystToken=\{analystToken\}/, 'dashboard must forward the token to IncidentDetail');
});
