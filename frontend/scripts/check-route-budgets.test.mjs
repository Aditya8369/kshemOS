import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { gzipSync } from 'node:zlib';
import { measureRoutes } from './check-route-budgets.mjs';

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'route-budget-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, '.vite'));
  const manifest = {
    'index.html': { file: 'entry.js', isEntry: true, imports: ['shared'], css: ['common.css'], dynamicImports: ['route', 'other'] },
    shared: { file: 'shared.js', imports: ['cycle'], css: ['common.css'] },
    cycle: { file: 'cycle.js', imports: ['shared'] },
    route: { file: 'route.js', imports: ['shared'], css: ['common.css', 'route.css'] },
    other: { file: 'other.js' },
  };
  const assets = { 'entry.js': 'entry', 'shared.js': 'shared', 'cycle.js': 'cycle', 'route.js': 'route',
    'other.js': 'not part of selected route', 'common.css': 'common', 'route.css': 'route style' };
  for (const [file, value] of Object.entries(assets)) writeFileSync(join(root, file), value);
  const save = () => writeFileSync(join(root, '.vite/manifest.json'), JSON.stringify(manifest));
  save();
  const config = { entry: 'index.html', routes: [
    { name: 'home', maxGzipBytes: 1000 },
    { name: 'route', module: 'route', maxGzipBytes: 1000 },
  ] };
  return { root, manifest, save, config, assets };
}

test('cold closures deduplicate shared files and terminate static cycles; unrelated dynamic routes are excluded', t => {
  const { root, config, assets } = fixture(t);
  const [home, route] = measureRoutes(root, config);
  assert.deepEqual(home.files, ['common.css', 'cycle.js', 'entry.js', 'shared.js']);
  assert.deepEqual(route.files, ['common.css', 'cycle.js', 'entry.js', 'route.css', 'route.js', 'shared.js']);
  assert.equal(route.gzipBytes, route.files.reduce((sum, f) => sum + gzipSync(assets[f], { level: 9 }).length, 0));
  assert.ok(home.passed && route.passed);
});

test('deliberately lowering the route budget makes the CLI fail and identify the route', t => {
  const { root, config } = fixture(t);
  config.routes[1].maxGzipBytes = 1;
  const configPath = join(root, 'config.json');
  const reportPath = join(root, 'report.json');
  writeFileSync(configPath, JSON.stringify(config));
  const result = spawnSync(process.execPath, [
    fileURLToPath(new URL('./check-route-budgets.mjs', import.meta.url)),
    '--dist', root, '--config', configPath, '--report', reportPath,
  ], { encoding: 'utf8' });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /Performance budget exceeded: route:/);
});

test('missing dynamic route, missing asset and eager route regressions fail closed', t => {
  const { root, config, manifest, save } = fixture(t);
  delete manifest.route;
  save();
  assert.throws(() => measureRoutes(root, config), /Missing manifest item/);
  manifest.route = { file: 'missing.js' };
  save();
  assert.throws(() => measureRoutes(root, config), /ENOENT/);
  manifest['index.html'].imports.push('route');
  manifest.route.file = 'route.js';
  save();
  assert.throws(() => measureRoutes(root, config), /not a separate dynamic entry/);
});
