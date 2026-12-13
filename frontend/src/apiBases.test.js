import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (name) => readFileSync(join(here, name), 'utf8');

const STORES = [
  'syndicateTriageStore.js',
  'takedownStore.js',
  'regionalThreatMeshStore.js',
  'cliSpoofStore.js',
  'voiceHotlineStore.js',
  'stageUniformInspectorStore.js',
  'evidenceAffidavitStore.js',
  'voiceDeepfakeStore.js',
  'liveCallSafetyStore.js',
  'multilingualSpeechStore.js',
];

test('every store derives its API base from VITE_API_URL (no hardcoded relative bases)', () => {
  for (const store of STORES) {
    const source = read(store);
    assert.match(
      source,
      /import\.meta\.env\??\.VITE_API_URL/,
      `${store} must honor VITE_API_URL`,
    );
    assert.doesNotMatch(
      source,
      /const API_BASE = '\/api\//,
      `${store} must not hardcode a relative API_BASE`,
    );
    assert.doesNotMatch(
      source,
      /fetch\(\s*['`]\/api\//,
      `${store} must not fetch bare /api literals`,
    );
  }
});
