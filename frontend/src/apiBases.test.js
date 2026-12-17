import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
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

const MODULE_DIRS = ['components', 'pages'];

function moduleFiles() {
  const files = [];
  for (const dir of MODULE_DIRS) {
    for (const rel of readdirSync(join(here, dir), { recursive: true })) {
      if (!/\.(js|jsx)$/.test(rel) || rel.endsWith('.test.js')) continue;
      files.push({ label: `${dir}/${rel}`, path: join(here, dir, rel) });
    }
  }
  return files;
}

test('no component reads an undocumented API base variable', () => {
  const offenders = moduleFiles()
    .filter(({ path }) => readFileSync(path, 'utf8').includes('VITE_API_BASE_URL'))
    .map(({ label }) => label);

  assert.deepEqual(offenders, [], 'only VITE_API_URL is documented and wired');
});

test('every component API base honours VITE_API_URL and never pins localhost', () => {
  const offenders = [];

  for (const { label, path } of moduleFiles()) {
    const source = readFileSync(path, 'utf8');
    if (!/const API_BASE\s*=/.test(source)) continue;
    if (!/import\.meta\.env\??\.VITE_API_URL/.test(source)) {
      offenders.push(`${label}: API_BASE must use VITE_API_URL`);
    }
    if (/http:\/\/localhost:8000/.test(source)) {
      offenders.push(`${label}: API_BASE must not pin localhost`);
    }
  }

  assert.deepEqual(offenders, []);
});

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
