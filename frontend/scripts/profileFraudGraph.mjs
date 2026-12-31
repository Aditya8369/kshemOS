// Reproducible CPU-side profile. This is not a browser paint/frame benchmark.
import { performance } from 'node:perf_hooks';
import {
  buildGraphIndex, projectGraph, graphLayout, expandNeighborhood, pageWindow,
} from '../src/fraudGraphProjection.js';

const generate = (size) => Array.from({ length: size }, (_, i) => ({
  edge_id: `edge-${i}`, source: 'root', target: `account-${String(i).padStart(5, '0')}`,
  relationship_type: 'SHARED_DEVICE', provenance: 'synthetic',
}));

function oldPrepare(edges) {
  const neighbors = [...new Set(edges.map((edge) => edge.target))];
  return neighbors.map((id, i) => {
    const angle = i / neighbors.length * 2 * Math.PI - Math.PI / 2;
    return {
      id, x: 160 + 100 * Math.cos(angle), y: 140 + 100 * Math.sin(angle),
      relationship: edges.find((edge) => edge.source === id || edge.target === id)?.relationship_type,
    };
  });
}

function measure(fn) {
  const start = performance.now();
  const value = fn();
  return { value, ms: (performance.now() - start).toFixed(2) };
}

const rows = [];
for (const size of [100, 1000, 10000]) {
  const edges = generate(size);
  const baseline = measure(() => oldPrepare(edges));
  const indexed = measure(() => buildGraphIndex({ centerId: 'root', edges }));
  const index = indexed.value;
  const bounded = measure(() => {
    let view = projectGraph(index, { budget: 40 });
    while (view.nodeIds.length < 40) {
      const requested = expandNeighborhood(index, view.nodeIds, 'root', 40);
      if (requested.length === view.nodeIds.length) break;
      view = projectGraph(index, { budget: 40, requested });
    }
    return { view, layout: graphLayout(view.nodeIds), cards: pageWindow(edges, 0).items };
  });
  rows.push({
    neighbors: size,
    oldNodes: baseline.value.length + 1,
    oldEdges: size,
    oldEvidenceCards: size,
    oldPrepareMs: baseline.ms,
    indexMs: indexed.ms,
    expandAndLayoutMs: bounded.ms,
    boundedNodes: bounded.value.layout.points.length,
    boundedEdges: bounded.value.view.visibleEdges.length,
    boundedEvidenceCards: bounded.value.cards.length,
  });
}
console.table(rows);
