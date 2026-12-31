import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../..');
const SELF = resolve(fileURLToPath(import.meta.url));

const STRAY_MARKER = /^\s*(?:<{7}|>{7}|={7}\s*$|(?:feat|fix)\/[a-zA-Z0-9._-]+\s*$)/m;

function collectSourceFiles(dir) {
  const files = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectSourceFiles(full));
    } else if (entry.isFile() && /\.(js|jsx)$/.test(entry.name) && full !== SELF) {
      files.push(full);
    }
  }
  return files;
}

test('frontend source and test files contain no stray merge or branch markers', () => {
  for (const file of collectSourceFiles(join(root, 'frontend/src'))) {
    const src = readFileSync(file, 'utf8');
    const rel = relative(root, file).replaceAll('\\', '/');
    assert.doesNotMatch(src, STRAY_MARKER, `${rel} contains a stray merge/branch marker`);
  }
});
