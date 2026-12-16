# Baseline synthetic fixture configuration

This checked-in file is configuration only; it contains no citizen, incident, transaction, or evidence records. Generate the reproducible 12-incident baseline locally:

```bash
cd backend
export KSHEMOS_ENVIRONMENT=test
export KSHEMOS_ALLOW_SYNTHETIC_DATA=1
python -m app.synthetic_data.cli generate --config tests/fixtures/synthetic/baseline-config.json --output .local-synthetic/baseline
python -m app.synthetic_data.cli validate .local-synthetic/baseline/dataset.json
```

The generated directory is intentionally ignored by source control. Never feed production records into this generator or copy generated fixtures into production. Synthetic output is not evidence, a real complaint, or a verified threat report.
