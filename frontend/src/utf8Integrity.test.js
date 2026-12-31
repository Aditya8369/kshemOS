import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '../..');
const SELF = resolve(fileURLToPath(import.meta.url));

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

const FILES = [
  ...collectSourceFiles(join(root, 'frontend/src')),
  join(root, 'backend/app/main.py'),
];

const MOJIBAKE = /Ã|â€|âš|ðŸ|Â·|Â§|âœ|âˆ’/;

test('shipped UI and API metadata contain no double-encoded UTF-8 mojibake', () => {
  for (const file of FILES) {
    const src = readFileSync(file, 'utf8');
    const rel = relative(root, file).replaceAll('\\', '/');
    assert.doesNotMatch(src, MOJIBAKE, `${rel} contains mojibake`);
  }
});
