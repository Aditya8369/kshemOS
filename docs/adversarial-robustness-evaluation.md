# Adversarial Robustness Evaluation

## Purpose

This module provides an isolated, reproducible evaluation harness for
multimodal scam-detection robustness. It evaluates text, URLs, images,
and WAV audio using deterministic transformations.

It is an evaluation utility, not a production incident-processing service.

## Dataset governance

- Every case records its schema version, modality, sample SHA-256,
  expected label, provenance, and contributor.
- New cases begin in pending status.
- Acceptance or rejection requires an independent reviewer.
- Contributors cannot review their own cases.
- Reviewed cases cannot be reviewed again.
- Registry access returns snapshots rather than mutable internal records.
- Evaluation datasets must be maintained separately from live incident,
  citizen-report, and notification stores.
- Use synthetic or explicitly approved, privacy-reviewed samples.
- Do not include personal information unless its use is authorized.

## Supported transformations

| Modality | Transformation |
|---|---|
| Text | Whitespace, Unicode confusables, segmentation |
| URL | Mixed case, encoded path, redirect wrapper |
| Image | Resize, JPEG compression, benign brightness variation |
| Audio | Resampling, deterministic background noise, segment padding |

Transformations are bounded and local. URL transformations never retrieve
remote content. The evaluation harness does not execute scripts or
download remote resources.

Audio inputs must be valid WAV data. Image and audio processing enforce
input and decoded-data limits.

## Reproducibility

Every evaluation requires pinned:

- Detector version
- Ruleset version
- Model version
- Dataset schema version

Transformations use deterministic parameters and seeded randomness.
Reports include original and transformed sample hashes, evaluator version,
timestamps, results, failures, and a SHA-256 report digest.

The report digest provides integrity identification. It is not a
cryptographic signature or proof of publisher identity.

## Metrics

- Precision: true positives divided by predicted positives.
- Recall: true positives divided by actual positives.
- False-positive rate: false positives divided by actual negatives.
- False-negative rate: false negatives divided by actual positives.
- Coverage: successfully completed detector evaluations divided by
  attempted transformations.

Coverage must be interpreted alongside failure counts. A low coverage
result means detector or transformation execution was incomplete; it
must not be interpreted as good detection performance.

Metrics are reported overall and by modality, transformation family,
and severity grouping.

## Regression analysis

Reports can compare precision, recall, false-positive rate, and
false-negative rate against a supplied baseline.

A negative recall delta or positive false-positive-rate delta can
indicate a regression. Comparisons should use equivalent datasets,
transformation sets, and pinned evaluation conditions.

## Execution controls

Default limits:

- 500 accepted cases per run.
- 20 MB aggregate sample data per run.
- Text samples up to 100,000 characters.
- URL samples up to 4,096 characters.
- Images up to 5 MB and 20 million decoded pixels.
- Audio up to 10 MB and 5 million decoded samples.

Callers can provide a cancellation check. Cancelled runs raise
EvaluationCancelled rather than returning a misleading partial report.

## Production isolation

The evaluator receives a detector callable through dependency injection.
It does not itself create incidents, update citizen reports, send
notifications, or write to production stores.

Integrations must use an evaluation-only detector adapter and must not
connect evaluation execution to production side-effect workflows.

## Limitations

The current registry is in-memory and is not a durable multi-user
database. The report digest is SHA-256, not a digital signature.
The harness exposes evaluation functions but does not itself provide
a persistent historical dashboard or background job queue.
