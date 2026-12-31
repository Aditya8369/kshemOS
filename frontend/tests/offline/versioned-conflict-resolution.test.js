import test from 'node:test';
import assert from 'node:assert/strict';
import {
  computeNestedDiff,
  computeStructuredDiff,
  isVersionConflictStatus,
  resolveThreeWayMerge,
} from '../../src/utils/conflictDiff.js';
import { planIncidentMerge } from '../../src/incidentDashboard.js';

test('isVersionConflictStatus distinguishes 409/412 from network/auth/server errors', () => {
  assert.equal(isVersionConflictStatus(409), true);
  assert.equal(isVersionConflictStatus(412), true);
  assert.equal(isVersionConflictStatus(500), false);
  assert.equal(isVersionConflictStatus(401), false);
  assert.equal(isVersionConflictStatus(0), false);
});

test('computeStructuredDiff produces deterministic, non-mutating base/local/server diffs', () => {
  const base = { status: 'open', severity: 'medium', tags: ['a'] };
  const local = { status: 'in_progress', severity: 'medium', tags: ['a', 'b'] };
  const server = { status: 'resolved', severity: 'high', tags: ['a'] };

  const diff = computeStructuredDiff(base, local, server);
  assert.deepEqual(
    diff.map((d) => d.field),
    ['severity', 'status', 'tags']
  );

  const statusEntry = diff.find((d) => d.field === 'status');
  assert.equal(statusEntry.hasConflict, true);
  assert.equal(statusEntry.base, 'open');
  assert.equal(statusEntry.local, 'in_progress');
  assert.equal(statusEntry.server, 'resolved');

  const severityEntry = diff.find((d) => d.field === 'severity');
  assert.equal(severityEntry.hasConflict, false);
  assert.equal(severityEntry.serverChanged, true);

  const tagsEntry = diff.find((d) => d.field === 'tags');
  assert.equal(tagsEntry.hasConflict, false);
  assert.equal(tagsEntry.localChanged, true);

  // Mutating diff output does not mutate inputs
  tagsEntry.local.push('mutated');
  assert.deepEqual(local.tags, ['a', 'b']);
});

test('planIncidentMerge merges non-overlapping edits and flags overlapping conflicts', () => {
  const base = { status: 'open', severity: 'medium', assigned_to: 'OFF-1' };
  const localChanges = { status: 'in_progress', assigned_to: 'OFF-2' };
  const serverIncident = { status: 'resolved', severity: 'high', assigned_to: 'OFF-1', version: 2 };

  const { patch, conflicts } = planIncidentMerge(localChanges, serverIncident, base);
  assert.equal(patch.assigned_to, 'OFF-2');
  assert.ok('status' in conflicts);
});

test('computeNestedDiff merges disjoint nested edits without false conflicts', () => {
  const base = { location: { city: 'Delhi', pinCode: '110001' }, status: 'open' };
  const local = { location: { city: 'Mumbai', pinCode: '110001' }, status: 'open' };
  const server = { location: { city: 'Delhi', pinCode: '110002' }, status: 'escalated' };

  const diff = computeNestedDiff(base, local, server);
  const byPath = Object.fromEntries(diff.map((d) => [d.path, d]));

  assert.equal(byPath['location.city'].localChanged, true);
  assert.equal(byPath['location.city'].hasConflict, false);
  assert.equal(byPath['location.pinCode'].serverChanged, true);
  assert.equal(byPath['location.pinCode'].hasConflict, false);
  assert.equal(byPath.status.serverChanged, true);
  assert.equal(byPath.status.hasConflict, false);
});

test('resolveThreeWayMerge handles conflicts, deletions, array union, and rejects prototype keys', () => {
  const base = {
    meta: { owner: 'OFF-1', note: 'initial' },
    tags: ['a'],
    obsolete: 'remove-me',
  };
  const local = {
    meta: { owner: 'OFF-2', note: 'local-edit' },
    tags: ['a', 'b'],
  };
  const server = {
    meta: { owner: 'OFF-3', note: 'initial' },
    tags: ['a', 'c'],
    obsolete: 'remove-me',
  };

  // Without resolution, meta.owner stays unresolved
  const partial = resolveThreeWayMerge(base, local, server, {}, { arrayStrategy: 'union' });
  assert.equal(partial.unresolvedConflicts.length, 1);
  assert.equal(partial.unresolvedConflicts[0].path, 'meta.owner');
  assert.equal(partial.merged.meta.note, 'local-edit');
  assert.equal('obsolete' in partial.merged, false);
  assert.deepEqual(partial.merged.tags, ['a', 'b', 'c']);

  // With explicit per-path resolution
  const resolved = resolveThreeWayMerge(
    base,
    local,
    server,
    { 'meta.owner': 'server' },
    { arrayStrategy: 'union' }
  );
  assert.equal(resolved.unresolvedConflicts.length, 0);
  assert.equal(resolved.merged.meta.owner, 'OFF-3');

  // Prototype-pollution keys are ignored safely
  const unsafe = JSON.parse('{"__proto__":{"polluted":true},"safe":1}');
  const safeMerge = resolveThreeWayMerge({}, unsafe, {});
  assert.equal(safeMerge.merged.safe, 1);
  assert.equal(({}).polluted, undefined);
});
