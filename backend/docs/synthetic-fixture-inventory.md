# Synthetic fixture inventory and migration policy

This inventory records the repository's existing hand-authored demo/test data areas reviewed for issue #448. These are authored examples and must remain fictional; production incident, citizen, financial, or evidence records must never be copied into these paths.

| Area | Current location | Intended use | Governance |
|---|---|---|---|
| Fraud graph seed | `backend/app/data/seed_graph.py` | Fraud-graph demo nodes/edges | File identifies all accounts and edges as fabricated; keep account references in TEST namespaces. |
| Scam simulator scenarios | `backend/app/data/simulator_scenarios.py`, `frontend/src/simulatorEngine.js` | Guided citizen-awareness simulator | Caller identifiers use non-dialable TEST-PHONE values; do not add real telephone numbers or identity values. |
| Scam benchmark | `backend/app/data/labeled_scam_benchmark.py`, `frontend/src/benchmarkDataset.js` | Rule/model evaluation examples | Narrative-only fictional transcripts; never include copied complaints or real caller metadata. |
| Evidence service seed | `backend/app/services/evidence.py`, exercised by `backend/tests/test_evidence.py` | Chain-of-custody UI and service tests | Test records are illustrative metadata; synthetic evidence must never be presented as admissible or verified evidence. |
| Incident service seed | `backend/app/services/incidents.py`, exercised by `backend/tests/test_incidents.py` | Incident dashboard and evidence tests | Sample records are in-memory demo fixtures, not an operational case feed. |
| Frontend custom dataset | `frontend/src/utils/datasetManager.js`, `frontend/src/components/DatasetManager.jsx` | User-imported awareness examples | Local browser dataset import/export is not an incident/evidence ingestion path; validate before persistence. |
| Backend tests | `backend/tests/test_*.py` | Unit/API contract tests | Keep values purpose-built and non-routable; use the governed generator for linked citizen/incident/evidence scenarios. |

## Migration rule

New linked records belong in `backend/app/synthetic_data` and should be created from a seed/configuration, not copied from production or manually copied from another environment. Existing focused unit tests may retain small inline values when they are isolated test inputs rather than exported fixture datasets. If a test needs a linked incident/citizen/transaction/evidence graph, use the generator's application payload export and validate it against current Pydantic contracts.

The `synthetic-data-safety` workflow generates the baseline configuration, scans the complete export, and runs generator/privacy/schema tests. Any newly checked-in JSON fixture under `backend/tests/fixtures/synthetic` is scanned by the same validator.

Synthetic data is not evidence, a real complaint, or a verified threat report.
