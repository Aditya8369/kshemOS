// Presentation-only projection of the records already delivered by the graph API.
export const NODE_BUDGETS = [8, 16, 24, 40];
export const DEFAULT_NODE_BUDGET = 16;
export const MAX_VISIBLE_EDGES = 120;
export const PAGE_SIZE = 8;
const EXPANSION_BATCH = 6;

const compare = (a, b) => a < b ? -1 : a > b ? 1 : 0;
const validId = (id) => typeof id === 'string' && id.length > 0;

export function edgeKey(edge) {
  if (validId(edge.edge_id)) return `id:${edge.edge_id}`;
  return `record:${JSON.stringify([
    edge.source, edge.target, edge.relationship_type, edge.provenance,
    edge.source_signal, edge.observed_at, edge.confidence, edge.annotation,
  ])}`;
}

export function buildGraphIndex({ centerId, edges = [], paths = [], neighbors = [], relationships = [] }) {
  const nodes = new Set();
  const entries = new Map();
  const recordsById = new Map();
  const adjacency = new Map();
  function addNode(id) {
    if (validId(id)) nodes.add(id);
  }
  function addEdge(edge, presentationOnly = false) {
    if (!edge || !validId(edge.source) || !validId(edge.target)) return;
    addNode(edge.source);
    addNode(edge.target);
    const key = presentationOnly ? `legacy:${JSON.stringify([edge.source, edge.target])}` : edgeKey(edge);
    if (entries.has(key)) return;
    const entry = { key, edge, presentationOnly };
    entries.set(key, entry);
    if (!presentationOnly && validId(edge.edge_id)) recordsById.set(edge.edge_id, entry);
    for (const id of new Set([edge.source, edge.target])) {
      if (!adjacency.has(id)) adjacency.set(id, []);
      adjacency.get(id).push(entry);
    }
  }

  addNode(centerId);
  for (const edge of edges) addEdge(edge);
  for (const path of paths) {
    for (const id of path.accounts || []) addNode(id);
    for (const edge of path.edge_explanations || []) addEdge(edge);
  }
  // Legacy honeypot inputs are display hints, not reviewable evidence records.
  neighbors.forEach((id, index) => {
    addNode(id);
    if (!edges.length && !paths.length && validId(centerId) && id !== centerId) {
      addEdge({
        source: centerId, target: id,
        relationship_type: relationships[index % Math.max(relationships.length, 1)] || 'CONNECTED',
      }, true);
    }
  });
  for (const entriesForNode of adjacency.values()) {
    entriesForNode.sort((a, b) => compare(a.key, b.key));
  }
  return {
    centerId, nodeIds: [...nodes].sort(compare), nodes, adjacency,
    records: [...entries.values()].filter((entry) => !entry.presentationOnly).map((entry) => entry.edge),
    recordsById, edgeCount: entries.size,
  };
}

export function matchesGraphFilters(entry, relationship = 'all', provenance = 'all') {
  if (entry.presentationOnly) return relationship === 'all' && provenance === 'all';
  return (relationship === 'all' || entry.edge.relationship_type === relationship)
    && (provenance === 'all' || entry.edge.provenance === provenance);
}

function neighborsOf(index, id, relationship, provenance) {
  const ids = new Set();
  for (const entry of index.adjacency.get(id) || []) {
    if (!matchesGraphFilters(entry, relationship, provenance)) continue;
    const other = entry.edge.source === id ? entry.edge.target : entry.edge.source;
    if (other !== id) ids.add(other);
  }
  return [...ids].sort(compare);
}

export function normalizeBudget(budget) {
  const value = Number(budget);
  return Number.isFinite(value) ? Math.max(4, Math.min(40, Math.floor(value))) : DEFAULT_NODE_BUDGET;
}

export function projectGraph(index, {
  budget = DEFAULT_NODE_BUDGET, requested = null, inspectedId,
  selectedEdgeId, relationship = 'all', provenance = 'all',
} = {}) {
  const limit = normalizeBudget(budget);
  const selected = index.recordsById.get(selectedEdgeId);
  // Keep the existing graph order where possible. Pin the selected node and
  // both selected edge endpoints before trimming a reduced budget.
  const initial = requested ?? [
    index.centerId,
    ...neighborsOf(index, index.centerId, relationship, provenance).slice(0, EXPANSION_BATCH),
  ];
  const pins = [index.centerId, inspectedId, selected?.edge.source, selected?.edge.target]
    .filter((id) => index.nodes.has(id));
  const pinned = new Set(pins);
  const ids = [...new Set([...initial, ...pins])].filter((id) => index.nodes.has(id));
  const keep = new Set(pins);
  for (const id of ids) {
    if (keep.size >= limit) break;
    keep.add(id);
  }
  const nodeIds = ids.filter((id) => keep.has(id));
  // Center remains first even if a caller supplies an arbitrary request list.
  if (nodeIds.includes(index.centerId)) {
    nodeIds.splice(nodeIds.indexOf(index.centerId), 1);
    nodeIds.unshift(index.centerId);
  }

  const visible = new Set(nodeIds);
  const found = new Map();
  for (const id of nodeIds) {
    for (const entry of index.adjacency.get(id) || []) {
      if (visible.has(entry.edge.source) && visible.has(entry.edge.target)
          && matchesGraphFilters(entry, relationship, provenance)) {
        found.set(entry.key, entry);
      }
    }
  }
  const orderedEdges = [...found.values()].sort((a, b) => compare(a.key, b.key));
  // Put the review selection first when an edge cap would otherwise hide it.
  const selectedEntry = selected && found.get(selected.key);
  const visibleEdges = selectedEntry
    ? [selectedEntry, ...orderedEdges.filter((entry) => entry.key !== selectedEntry.key)].slice(0, MAX_VISIBLE_EDGES)
    : orderedEdges.slice(0, MAX_VISIBLE_EDGES);
  return {
    nodeIds, visibleEdges, hiddenNodeCount: index.nodeIds.length - nodeIds.length,
    hiddenEligibleEdgeCount: found.size - visibleEdges.length,
    hiddenEdgeCount: index.edgeCount - visibleEdges.length,
    selectedEdgeVisible: Boolean(selectedEntry),
    // Counts refer only to records in the current response; there may be
    // relationships beyond the API's returned neighborhood.
    pinnedIds: pinned,
  };
}

export function expandableNeighbors(index, nodeIds, nodeId, relationship = 'all', provenance = 'all') {
  if (!nodeIds.includes(nodeId)) return [];
  const visible = new Set(nodeIds);
  return neighborsOf(index, nodeId, relationship, provenance).filter((id) => !visible.has(id));
}

export function expandNeighborhood(index, nodeIds, nodeId, budget, relationship = 'all', provenance = 'all') {
  const remaining = Math.max(0, normalizeBudget(budget) - nodeIds.length);
  const next = expandableNeighbors(index, nodeIds, nodeId, relationship, provenance)
    .slice(0, Math.min(remaining, EXPANSION_BATCH));
  return [...nodeIds, ...next];
}

export function pageWindow(items, page, pageSize = PAGE_SIZE) {
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const current = Math.max(0, Math.min(pages - 1, page));
  return { items: items.slice(current * pageSize, (current + 1) * pageSize), page: current, pages };
}

export function graphLayout(nodeIds) {
  const count = Math.max(0, nodeIds.length - 1);
  // Concentric rings avoid putting 40 labels at the same tiny radius.
  const size = count <= 7 ? [320, 280] : count <= 21 ? [420, 420] : [600, 600];
  const cx = size[0] / 2, cy = size[1] / 2;
  const points = [{ id: nodeIds[0], x: cx, y: cy }].filter((point) => validId(point.id));
  let offset = 1;
  for (const [capacity, radius] of [[7, 94], [14, 165], [18, 245]]) {
    const length = Math.min(capacity, nodeIds.length - offset);
    if (length <= 0) break;
    for (let i = 0; i < length; i++) {
      const angle = i / capacity * 2 * Math.PI - Math.PI / 2;
      points.push({ id: nodeIds[offset + i], x: cx + radius * Math.cos(angle), y: cy + radius * Math.sin(angle) });
    }
    offset += length;
  }
  return { cx, cy, width: size[0], height: size[1], points };
}
