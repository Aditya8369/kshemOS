import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../..');
const FILES = [
  'frontend/src/components/IncidentDashboardView.jsx',
  'frontend/src/components/OfficerCommandCenter.jsx',
  'frontend/src/components/ScamIntelligencePage.jsx',
  'frontend/src/components/incidentDashboard/IncidentDetail.jsx',
  'backend/app/main.py',
];

const MOJIBAKE = /Ã|â€|âš|ðŸ|Â·|âœ|âˆ’/;

test('shipped UI and API metadata contain no double-encoded UTF-8 mojibake', () => {
  for (const rel of FILES) {
    const src = readFileSync(join(root, rel), 'utf8');
    assert.doesNotMatch(src, MOJIBAKE, `${rel} contains mojibake`);
  }
});
