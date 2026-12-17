# Synthetic data and fixture governance

KshemOS development and test workflows must not use copied citizen, incident, financial, or evidence records. The generator under `app.synthetic_data` creates fictional linked records from a deterministic seed. It has no database connection and accepts no production-data input.

## Safety boundary

- Generation and CLI operations require `KSHEMOS_ALLOW_SYNTHETIC_DATA=1` and an environment of `development`, `dev`, `test`, or `local`; production and unknown environments fail closed.
- Contacts use `example.invalid` and non-dialable `TEST-PHONE-xxxxx` identifiers rather than usable phone numbers. Account references begin `TEST-ACCT-`; generated API transaction payloads use the non-routable `TEST-IFSC-NOT-VALID` IFSC placeholder. No identity or payment credentials are generated.
- Use `KSHEMOS_SYNTHETIC_BLOCKLIST` (newline-separated) to provide known production identifiers to reject. Never place real identifiers in a committed blocklist.
- Fixture exports are JSON only. Keep generated exports in ignored local directories and outside production workflows.
- Synthetic evidence metadata is illustrative and must never be represented as evidence, a real complaint, or a verified threat report.

## Generate and validate

From `backend/`:

```bash
export KSHEMOS_ENVIRONMENT=test
export KSHEMOS_ALLOW_SYNTHETIC_DATA=1
python -m app.synthetic_data.cli generate --seed 448 --size 100 --language hi --region Delhi --output .local-synthetic/demo
python -m app.synthetic_data.cli validate .local-synthetic/demo
python -m app.synthetic_data.cli remove .local-synthetic/demo
```

The CLI also accepts `--config` with a JSON configuration. Supported languages are `en`, `hi`, `bn`, and `ta`; supported regions are Delhi, Mumbai, Kolkata, Chennai, and Pune. Size is bounded to 1–10,000. Scenario switches cover duplicate reports, delayed analyst activity/notifications, suspicious transaction sequences, and incomplete evidence metadata. The bundle includes `dataset.json`, `application-payloads.json`, and `manifest.json`. The manifest records generator/schema versions, seed, configuration, record counts, and a synthetic-only warning. Application payloads are revalidated on load and must match the source dataset. Graph nodes/edges use `TEST-ACCT-` references and are validated against the application graph-edge schema; notifications include explicit scheduled/delivered timestamps.

## Privacy validation and CI

The validator rejects non-reserved email addresses, Aadhaar/PAN, bank-account, payment-card, phone, UPI, and IFSC-like patterns; secret assignments and sensitive field names; and identifiers supplied through the local blocklist. Every generated collection is also checked against the real backend Pydantic contracts (`CitizenReportRequest`, `IncidentCreateRequest`, `Incident`, `UtrTransactionItem`, `EvidenceIngestRequest`, `EvidenceItem`, and `CustodialActionRequest`). CI runs the deterministic fixture test suite. Do not use real data as a seed, template, or source distribution. This generator is deliberately separate from application database and production credential configuration.

## Limitations

These fixtures are schema-shaped synthetic examples, not proof of production API acceptance, model accuracy, a real incident, evidence, or a verified threat report. Update schema versions and tests when application contracts change.
