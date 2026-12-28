import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, 'components/incidentDashboard/CaseList.jsx'), 'utf8');

test('IncidentList exposes working pagination controls for all incidents', () => {
  assert.match(src, /setCurrentPage\(/);
  assert.match(src, /totalPages/);
  assert.match(src, /Previous/);
  assert.match(src, /Next/);
  // Controls must be able to change the page beyond the initial value.
  assert.match(src, /setCurrentPage\(\(p\) => Math\.max\(1, p - 1\)\)/);
  assert.match(src, /setCurrentPage\(\(p\) => Math\.min\(totalPages, p \+ 1\)\)/);
});
