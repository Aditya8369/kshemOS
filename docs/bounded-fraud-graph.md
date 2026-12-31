# Bounded fraud graph exploration

The fraud graph explorer is a **presentation-only** projection of the records already delivered by the authenticated ring lookup or the offline demo. The API, risk scores, edge review IDs, and investigative results are unchanged.

## Navigation

- Choose a visible-node budget (8, 16, 24 or 40; default 16). Initial view shows the center and up to six known neighbors.
- Inspect any account on the graph or search the paginated account list. Inspection pins that account; **Expand** adds up to six of its unseen, filter-matching neighbors in deterministic account-ID order.
- When the budget is full, increase it, focus the inspected neighborhood, or reset the view. An explicit trace requests a new ring and starts a new exploration session.
- Selected review edges retain their original IDs and their endpoints stay in the projection even when the budget shrinks. Filtering can hide a selected edge without clearing its review selection.
- Use **List only** for keyboard-friendly inspection and relationship review without SVG. The account, drawn-connection, direct-evidence and explainable-path lists are paginated (eight items per page).
- The canvas draws actual source/target endpoints, including multi-hop and cyclic links. Duplicate explanations of the same edge ID are deduplicated for the canvas; distinct parallel edge IDs remain distinct. Legacy honeypot neighbor hints are visibly illustrative, not reviewable edge evidence.

A maximum of 120 connections are drawn even in a dense graph. Hidden accounts and connections are counted against the current response, with explicit messaging about budget, filters and unexplored neighborhoods. **Hidden or unreturned edges do not imply safe accounts.** The backend currently returns direct relationships and explainable paths up to two hops. This feature does not claim to fetch the entire graph, provide server-side pagination, or bound the size of the API response. Trace another ring for additional returned records.

## CPU-side profile

From `frontend/`:

~~~sh
node scripts/profileFraudGraph.mjs
node --test src/fraudGraphProjection.test.js src/fraudGraphView.test.js
~~~

The pre-change renderer mapped every direct neighbor into one fixed circle and performed a linear edge search for each neighbor, then produced every direct evidence card. The script reproduces that preparation work on synthetic star graphs and compares it to building the adjacency index and expanding to the maximum visible budget. It also reports display counts. Example single run on Node 24:

| Synthetic neighbors | Old nodes / edges / cards | Bounded nodes / edges / cards | Old prepare (ms) | Build index (ms) | Expand to 40 + layout (ms) |
| --- | --- | --- | ---: | ---: | ---: |
| 100 | 101 / 100 / 100 | 40 / 39 / 8 | 0.57 | 0.87 | 1.84 |
| 1,000 | 1,001 / 1,000 / 1,000 | 40 / 39 / 8 | 15.69 | 3.57 | 3.24 |
| 10,000 | 10,001 / 10,000 / 10,000 | 40 / 39 / 8 | 1281.77 | 24.82 | 26.04 |

These machine-dependent measurements are **not** full browser render, paint, FPS or end-to-end latency benchmarks. Index construction still scales with the response size; the projection bounds SVG and evidence-page rendering, not network or backend cost. The dense-graph test verifies the independent 120-edge cap.

## Regression coverage

Tests cover growing synthetic graphs, deterministic expansion in cycles, disconnected known accounts, original edge references, parallel relationship IDs, filter behavior, shrinking budgets, legacy display hints and empty inputs. Existing responsive layout, synthetic data, legend and node inspection tests remain in place.
