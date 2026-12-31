import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const read = (name) => readFileSync(join(here, name), 'utf8');

test('officer command center mounts the national 1930 queue drawer', () => {
  const occ = read('components/OfficerCommandCenter.jsx');
  assert.match(
    occ,
    /import National1930QueueDrawer from '\.\/National1930QueueDrawer'/,
    'the command center must import the drawer',
  );
  assert.match(occ, /<National1930QueueDrawer/, 'the drawer must be rendered');
  assert.match(
    occ,
    /onQueueCountChange=\{setLive1930Count\}/,
    'the header badge must receive the live queue count',
  );
});

test('national 1930 drawer derives its API base from VITE_API_URL', () => {
  const drawer = read('components/National1930QueueDrawer.jsx');
  assert.match(
    drawer,
    /const API_BASE = \(import\.meta\.env\.VITE_API_URL \|\| ""\)/,
    'the drawer must honour VITE_API_URL',
  );
  assert.doesNotMatch(drawer, /VITE_API_BASE_URL/, 'undocumented env var must not be read');
  assert.doesNotMatch(
    drawer,
    /http:\/\/localhost:8000/,
    'the drawer must not pin an absolute localhost origin',
  );
});

test('the officer console rendered by the shell is the wired component', () => {
  const app = read('App.jsx');
  assert.match(
    app,
    /const OfficerCommandCenter = lazy\(\(\) => import\('\.\/components\/OfficerCommandCenter'\)\)/,
    'App.jsx must render the component that mounts the drawer',
  );
});
