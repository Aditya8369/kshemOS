import test from 'node:test';
import assert from 'node:assert/strict';
import { computeStructuredDiff, isVersionConflictStatus } from '../../src/utils/conflictDiff.js';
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
