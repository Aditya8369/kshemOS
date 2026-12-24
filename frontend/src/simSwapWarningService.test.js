import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

test('simSwapWarningService derives API base from VITE_API_URL and exposes expected helpers', () => {
  const src = fs.readFileSync(path.join(__dirname, 'simSwapWarningService.js'), 'utf8');
  assert.match(src, /import\.meta\.env\?\.VITE_API_URL/);
  assert.match(src, /ingestSimSwapEventApi/);
  assert.match(src, /listSimSwapEventsApi/);
  assert.match(src, /runSimSwapAnalysisApi/);
  assert.match(src, /listSimSwapAlertsApi/);
  assert.match(src, /updateSimSwapAlertApi/);
  assert.match(src, /getSimSwapOverviewApi/);
});
