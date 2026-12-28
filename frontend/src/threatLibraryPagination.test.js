import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const src = readFileSync(join(here, 'components/ThreatLibraryPage.jsx'), 'utf8');

test('paginatedCases is computed in render scope, not inside an effect', () => {
  const lines = src.split('\n');
  const declIdx = lines.findIndex((l) => l.startsWith('  const paginatedCases'));
  const filterIdx = lines.findIndex((l) => l.startsWith('  const filteredCases'));
  const jsxIdx = lines.findIndex((l) => l.includes('paginatedCases.map('));
  assert.ok(declIdx > -1, 'paginatedCases must be declared in render scope (2-space indent)');
  assert.ok(filterIdx > -1 && declIdx > filterIdx, 'paginatedCases must follow filteredCases in render scope');
  assert.ok(jsxIdx > declIdx, 'declaration must precede JSX usage');
  assert.equal(src.includes('const totalPages'), true, 'totalPages must exist');
});


test('pagination controls let users reach cases beyond the first page', () => {
  assert.match(src, /setCurrentPage\(/);
  assert.match(src, /totalPages/);
  assert.match(src, /Previous|Prev/);
  assert.match(src, /Next/);
});
