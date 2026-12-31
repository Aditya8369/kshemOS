import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildGraphIndex, expandNeighborhood, expandableNeighbors, graphLayout,
  MAX_VISIBLE_EDGES, normalizeBudget, pageWindow, projectGraph,
} from './fraudGraphProjection.js';

const edge = (edge_id, source, target, overrides = {}) => ({
  edge_id, source, target, relationship_type: 'SHARED_DEVICE',
  provenance: 'synthetic', confidence: 0.5, ...overrides,
});
const star = (size) => Array.from({ length: size }, (_, i) =>
  edge(`edge-${i}`, 'root', `account-${String(i).padStart(5, '0')}`));

test('large synthetic stars stay within the node and edge budgets as expansion progresses', () => {
  for (const size of [10, 100, 1000, 10000]) {
    const index = buildGraphIndex({ centerId: 'root', edges: star(size) });
    for (const budget of [8, 16, 24, 40]) {
      let projected = projectGraph(index, { budget });
      for (let step = 0; step < 10; step++) {
        const requested = expandNeighborhood(index, projected.nodeIds, 'root', budget);
        projected = projectGraph(index, { budget, requested });
      }
      assert.equal(projected.nodeIds.length, Math.min(size + 1, budget));
      assert.equal(projected.hiddenNodeCount, size + 1 - projected.nodeIds.length);
      assert.equal(projected.visibleEdges.length, projected.nodeIds.length - 1);
      assert.equal(projected.hiddenEdgeCount, size - projected.visibleEdges.length);
      assert.equal(new Set(projected.nodeIds).size, projected.nodeIds.length);
      const layout = graphLayout(projected.nodeIds);
      assert.equal(layout.points.length, projected.nodeIds.length);
      assert.equal(new Set(layout.points.map((p) => p.id)).size, projected.nodeIds.length);
      const visible = new Set(projected.nodeIds);
      for (const { edge: record } of projected.visibleEdges) {
        assert.ok(visible.has(record.source) && visible.has(record.target));
      }
      for (const point of layout.points) {
        assert.ok(point.x >= 16 && point.x <= layout.width - 16);
        assert.ok(point.y >= 16 && point.y <= layout.height - 16);
      }
    }
  }
});

test('cyclic paths and repeated explanations expand deterministically without replacing edge identity', () => {
  const ab = edge('ab', 'a', 'b');
  const bc = edge('bc', 'b', 'c');
  const ca = edge('ca', 'c', 'a');
  const cd = edge('cd', 'c', 'd');
  const paths = [{ accounts: ['a', 'b', 'c'], edge_explanations: [ab, bc] },
    { accounts: ['a', 'c', 'd'], edge_explanations: [ca, cd] }];
  const index = buildGraphIndex({ centerId: 'a', edges: [ca, ab], paths });
  assert.equal(index.edgeCount, 4);
  assert.strictEqual(index.recordsById.get('ab').edge, ab);
  let projection = projectGraph(index, { budget: 8 });
  assert.deepEqual(projection.nodeIds, ['a', 'b', 'c']);
  const requested = expandNeighborhood(index, projection.nodeIds, 'c', 8);
  projection = projectGraph(index, { budget: 8, requested });
  assert.deepEqual(projection.nodeIds, ['a', 'b', 'c', 'd']);
  assert.deepEqual(expandableNeighbors(index, projection.nodeIds, 'c'), []);
  assert.deepEqual(expandNeighborhood(index, projection.nodeIds, 'a', 8), projection.nodeIds);
  assert.equal(projection.visibleEdges.length, 4);
  const reordered = buildGraphIndex({ centerId: 'a', edges: [ab, ca], paths: [...paths].reverse() });
  assert.deepEqual(projectGraph(reordered, { budget: 8, requested }).visibleEdges.map((e) => e.key),
    projection.visibleEdges.map((e) => e.key));
});

test('disconnected known accounts are inspectable without creating phantom connections', () => {
  const index = buildGraphIndex({ centerId: 'root', edges: [edge('ab', 'root', 'a')],
    paths: [{ accounts: ['isolated'], edge_explanations: [] }] });
  const initial = projectGraph(index);
  assert.equal(initial.hiddenNodeCount, 1);
  assert.deepEqual(expandableNeighbors(index, initial.nodeIds, 'root'), []);
  const selected = projectGraph(index, { inspectedId: 'isolated' });
  assert.ok(selected.nodeIds.includes('isolated'));
  assert.equal(selected.visibleEdges.length, 1);
  assert.deepEqual(expandableNeighbors(index, selected.nodeIds, 'isolated'), []);
});

test('budget shrink pins inspected account and actual selected edge endpoints; filtering does not clear the review', () => {
  const far = edge('far-evidence', 'far-left', 'far-right');
  const index = buildGraphIndex({ centerId: 'root', edges: [...star(50), far] });
  const requested = index.nodeIds;
  const projected = projectGraph(index, { budget: 4, requested, inspectedId: 'account-00049', selectedEdgeId: 'far-evidence' });
  assert.deepEqual(new Set(projected.nodeIds), new Set(['root', 'account-00049', 'far-left', 'far-right']));
  assert.strictEqual(projected.visibleEdges[0].edge, far);
  assert.equal(projected.selectedEdgeVisible, true);
  const filtered = projectGraph(index, { budget: 4, requested, selectedEdgeId: 'far-evidence', relationship: 'SAME_IP' });
  assert.equal(filtered.selectedEdgeVisible, false);
  assert.equal(filtered.visibleEdges.length, 0);
  assert.ok(filtered.nodeIds.includes('far-left') && filtered.nodeIds.includes('far-right'));
  assert.strictEqual(index.recordsById.get('far-evidence').edge, far);
});

test('dense graphs cap drawn connections and retain selected parallel relationship', () => {
  const records = Array.from({ length: 1500 }, (_, i) => edge(`id-${String(i).padStart(5, '0')}`, 'a', 'b'));
  const selected = records.at(-1);
  const index = buildGraphIndex({ centerId: 'a', edges: records });
  const projection = projectGraph(index, { selectedEdgeId: selected.edge_id });
  assert.equal(projection.visibleEdges.length, MAX_VISIBLE_EDGES);
  assert.equal(projection.hiddenEligibleEdgeCount, records.length - MAX_VISIBLE_EDGES);
  assert.strictEqual(projection.visibleEdges[0].edge, selected);
  assert.equal(index.records.length, records.length);
  assert.equal(pageWindow(index.records, 0).items.length, 8);
  assert.strictEqual(pageWindow(index.records, 9999).items.at(-1), selected);
});

test('filters govern expansion and do not fabricate legacy links as evidence', () => {
  const index = buildGraphIndex({ centerId: 'a', edges: [
    edge('ab', 'a', 'b'), edge('bc', 'b', 'c', { relationship_type: 'SAME_IP' }),
  ] });
  const initial = projectGraph(index, { relationship: 'SHARED_DEVICE' });
  assert.deepEqual(initial.nodeIds, ['a', 'b']);
  assert.deepEqual(expandNeighborhood(index, initial.nodeIds, 'b', 8, 'SHARED_DEVICE'), initial.nodeIds);
  assert.deepEqual(expandNeighborhood(index, initial.nodeIds, 'b', 8, 'SAME_IP'), ['a', 'b', 'c']);
  const legacy = buildGraphIndex({ centerId: 'a', neighbors: ['b'], relationships: ['SHARED_DEVICE'] });
  assert.equal(legacy.records.length, 0);
  assert.equal(projectGraph(legacy).visibleEdges[0].presentationOnly, true);
  assert.equal(projectGraph(legacy, { relationship: 'SHARED_DEVICE' }).visibleEdges.length, 0);
});

test('empty, isolated and malformed inputs stay bounded and non-mutating', () => {
  const empty = buildGraphIndex({ centerId: 'root' });
  assert.deepEqual(projectGraph(empty).nodeIds, ['root']);
  assert.deepEqual(projectGraph(buildGraphIndex({})).nodeIds, []);
  const record = Object.freeze(edge('ab', 'a', 'b'));
  const input = Object.freeze([record, null, { source: 'a' }]);
  const index = buildGraphIndex({ centerId: 'a', edges: input });
  assert.equal(index.edgeCount, 1);
  assert.strictEqual(projectGraph(index).visibleEdges[0].edge, record);
  assert.equal(normalizeBudget(-100), 4);
  assert.equal(normalizeBudget(10000), 40);
});
