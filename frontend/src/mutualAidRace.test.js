import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(join(here, 'components/jurisdiction/MutualAidRebalanceView.jsx'), 'utf8');

test('MutualAidRebalanceView tracks mount state to prevent post-unmount state updates', () => {
  assert.match(source, /\bmountedRef\s*=\s*useRef\s*\(\s*true\s*\)/);
  assert.match(source, /mountedRef\.current\s*=\s*false/);
});

test('MutualAidRebalanceView sequences loadData requests and drops stale/unmounted responses', () => {
  assert.match(source, /\bloadSeqRef\s*=\s*useRef\s*\(\s*0\s*\)/);
  assert.match(source, /const\s+requestId\s*=\s*\+\+loadSeqRef\.current/);
  assert.match(source, /!mountedRef\.current\s*\|\|\s*requestId\s*!==\s*loadSeqRef\.current/);
  assert.match(source, /requestId\s*===\s*loadSeqRef\.current/);
});

test('MutualAidRebalanceView sequences openTaskforceWorkspace and drops stale/unmounted responses', () => {
  assert.match(source, /\bworkspaceSeqRef\s*=\s*useRef\s*\(\s*0\s*\)/);
  assert.match(source, /const\s+requestId\s*=\s*\+\+workspaceSeqRef\.current/);
  assert.match(source, /!mountedRef\.current\s*\|\|\s*requestId\s*!==\s*workspaceSeqRef\.current/);
  assert.match(source, /requestId\s*===\s*workspaceSeqRef\.current/);
});
