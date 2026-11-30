# Phase 38 — Final release audit

Historical development record. For current instructions see the
[release verification guide](../release_verification.md).

## Confirmed defects and corrections

- Real native CLI and file-initialized full-driver BMI logging created an empty
  worker log directory before reservation, causing the fresh-directory guard
  to reject valid runs. The logger now creates only its needed directory.
- GeoPackage attribute queries now close read-only SQLite connections rather
  than relying on garbage collection. The checkpoint/certification inventory
  refuses nonempty SQLite WAL/rollback journals and output preflight protects
  the companion paths. A real WAL transaction regression demonstrates that
  committed database contents can change without changing main file bytes.
- The release gate previously verified the public contract but not framework
  source identity. Schema 3 evidence includes the current code/data fingerprint
  and rejects reports generated for different source. Legacy evidence must be
  recollected. This does not authenticate reports or pin the whole environment.
- The canonical package check rejects legacy Python-source directories beneath
  `src` without rejecting ignored bytecode-only remnants. Pytest is now a
  development extra rather than a runtime dependency.

## Scope and open release conditions

Scientific kernels, input schemas, RNG schedules, result schemas, numerical
fixtures and public BMI exchange variables are unchanged. Source fingerprints
intentionally invalidate older checkpoint resumes after framework changes.
Do not modify checkpoint metadata to bypass this.

The audit is not a new empirical calibration or exhaustive numerical proof.
Real Parquet and Excel integration, spawned Windows/Linux evidence with an
independent backend, full representative watershed runs and maintainer review
of conflicting MIT/Apache package license declarations remain release checks.
Native output reservation does not make concurrent CLI launches against the
same output directory safe; follow the existing single-writer policy.
