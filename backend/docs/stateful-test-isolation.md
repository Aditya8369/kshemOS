# Stateful backend test isolation

The bounded audit for #802 found that the incident API tests already reset incidents, but that reset also reaches shared SLA, CRDT and idempotency services. The graph test adapter can retain nodes across re-seeds, and calibrated model setup updates configuration without clearing nested history or the vocabulary cache. The custom rule engine and durable graph/rule registry tests already own their state through function-scoped objects and temporary SQLite files; their assertions are unchanged.

## Fixtures

| Fixture | Boundary |
| --- | --- |
| `isolated_incident_state` | Empty incidents, staffing, counters, idempotency ledger, outbox, CRDT, provisioned test-only SLA database, event broker and notification state, plus fresh scam configuration. |
| `isolated_graph_state` | Fresh NetworkX graph and backing store, canonical seeded nodes/edges and flag membership. |
| `isolated_scam_state` | Fresh model configuration, thresholds, rollout history, vocabulary and corpus vector cache. |

These are **opt-in**, function-scoped pytest fixtures. The existing incident and graph API tests adopt their corresponding fixtures, and the calibrated model suite uses the incident/scam fixture. Tests must not opt in if they intentionally exercise a different backing store. Original service bindings are restored even on failures. The temporary SLA database is private to a fixture invocation; no external database or Neo4j instance is reset. No production endpoint, application reset mechanism, or runtime configuration changes are introduced.

State assertions run before a fixture yields. Normal test mutations are allowed; explicit guard checks in the regression tests deliberately dirty each boundary and demonstrate failure, then verify a new scope is clean. The fixtures do not claim to isolate unrelated modules, external systems, background threads, or every process-wide cache. The citizen API's report store and shared HTTP middleware, for example, are outside this bounded scope. Use separate test-owned storage for persistent integration tests.

## Seeded order checks

From `backend/`, after installing requirements and dev requirements:

~~~sh
python -m pytest --state-order-seed 17 tests/test_stateful_isolation.py tests/test_calibrated_risk_model.py tests/test_graph_occ_isolation.py tests/test_custom_detection_rules.py tests/test_rule_versioning.py
~~~

Repeat with seeds 73 and 2026 (the CI job runs all three in separate pytest processes and fails if any run fails). The option sorts collected node IDs, then uses an isolated Python random generator to shuffle the list. It changes only order, not test inputs or expected results. Re-running the same seed with the same selected tests reproduces that order. With no option, normal pytest collection order is untouched.

The seeded job uses service-level tests to avoid requiring a full application import; API tests remain in the normal backend CI suite and may also be selected manually with the seed option. This is not a guarantee of global suite isolation, nor a detector of all possible ordering permutations. Expand coverage explicitly after auditing new boundaries.
