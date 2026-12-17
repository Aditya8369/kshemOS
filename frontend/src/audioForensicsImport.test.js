import test from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

test('AudioForensicsPanel relative imports resolve to real modules with the named exports', () => {
  const panelPath = join(here, 'components/AudioForensicsPanel.jsx');
  const source = readFileSync(panelPath, 'utf8');

  const importRe = /from\s+['"](\.[^'"]+)['"]/g;
  let match;
  let checked = 0;
  while ((match = importRe.exec(source)) !== null) {
    const specifier = match[1];
    const base = resolve(dirname(panelPath), specifier);
    const candidates = [base, `${base}.js`, `${base}.jsx`, join(base, 'index.js')];
    const found = candidates.find((c) => existsSync(c));
    assert.ok(found, `import ${specifier} must resolve to an existing file`);
    checked += 1;

    // Named imports must exist as exports in the resolved module.
    const stmtStart = source.lastIndexOf('import', match.index);
    const clause = source.slice(stmtStart, match.index);
    const names = [...clause.matchAll(/\{\s*([^}]+)\}/g)]
      .flatMap((m) => m[1].split(',').map((s) => s.trim()).filter(Boolean));
    const targetSource = readFileSync(found, 'utf8');
    for (const name of names) {
      assert.match(
        targetSource,
        new RegExp(`export\\s+(function|const|class)\\s+${name}\\b`),
        `${name} must be exported by ${specifier}`,
      );
    }
  }
  assert.ok(checked >= 1, 'at least one relative import checked');
});
