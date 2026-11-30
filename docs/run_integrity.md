# Run integrity and scientific provenance

[Documentation index](index.md) | [Framework architecture](framework_architecture.md)

The framework guards native output directories and selected-backend result
paths. These safeguards protect run identity; they do not validate scientific
assumptions.

## Checkpoint identity and verification

Version-3 backend selections now use **checkpoint envelope schema 3**. The
selection schema itself remains version 3, as before. `run.json` contains the
existing model configuration and scientific input hashes plus a software
manifest. The latter records SHA-256 hashes of framework `.py`, `.json` and
`.csv` files, Python implementation/version, OS/machine, and versions (or
explicit absence) of selected runtime distributions. When discoverable, the
external factory's module file is also hashed. Hashing the actual framework
files detects uncommitted scientific source edits without requiring Git.

Resume requires the same identity and validated per-realization records.
Legacy envelope versions 1 and 2 must start a new directory. Changing
`n_jobs` or `resume` alone still does not change the run identity.

A `.unverified-run.json` marker is written before workers start. The runner
rechecks identity after workers stop, including on ordinary exceptions, and
again immediately before atomic final publication. If verification succeeds,
the marker is removed and existing validated checkpoints may be reused.
If verification detects changed input/software or cannot read the required
files, the marker remains. Restoring the original inputs does **not** make
these checkpoints eligible for reuse. An old published result is retained.

A hard-killed process may leave both `.runner.lock` and the verification
marker. After confirming no writer is active, preserve the directory for
inspection and start a new checkpoint directory. **Do not delete the
verification marker or edit run metadata to force resume.** This deliberately
trades some recovery after hard crashes for scientific integrity. Ordinary
worker exceptions with successful identity verification remain resumable.

For checkpoint and certification fingerprints, SQLite/GeoPackage inputs must
not have a nonempty `-wal` or `-journal` file: committed changes may be stored
there rather than in the main database. Checkpoint and close database writers
before running; do not delete the journal to bypass validation. The SQLite
attribute-table readers open databases read-only and close connections
explicitly.

The verification is not a filesystem snapshot: mutations restored between
checks are not detectable. Keep data and code immutable, and run from a fresh
Python process using the intended installed environment. Declaring external
backend assets and other plugin files through `additional_input_files` is
still required. In-memory factories without source files are recorded as
unavailable; native binaries, transitive plugin dependencies, dependency
build contents, remote state and all OS settings are not comprehensively
fingerprinted. Retain environment lock files and external code/data for
scientific reproducibility. Additional hashing adds I/O overhead.

## Output safety

The selected-backend CLI checks all destinations together: coupled result,
analysis result, trace and ledger. It protects the selection and startup
manifests, model YAML, replay input, analysis configuration, recognized
scientific input roots, shapefile and SQLite companions, declared additional inputs,
framework source, the discoverable external factory file, and the entire
checkpoint directory. The programmatic selected-backend
entry points protect the inputs known to those entry points. Resolved paths
are compared, including existing aliases of the same filesystem file. A
result may replace an earlier result at a distinct destination, but cannot
replace an input or overlap the checkpoint namespace. Single and ensemble
JSON publication use unique same-directory temporary files.

Native runs require new or empty output directories. The CLI checks before
opening its log, and both the direct driver and the full-driver BMI reserve
the directory with `run_manifest.json` before scenario writes. Programmatic
callers may have created `log.txt` first; the driver logger does not create
worker log directories until needed. Other preexisting entries are
rejected. The manifest remains `incomplete` after a failed run, becomes
`complete` after all scenarios and trajectory output are collected, or
`partial` if the full-driver BMI is finalized before completing all scenarios.
The scientific file inventory excludes the manifest itself and subsequent
CLI plots. No automatic deletion or overwrite mode is provided. Use a fresh
`outputs` directory for a rerun or replay. Do not run concurrent native
CLI jobs against the same output directory.

## Configuration

The safe YAML loader rejects exact and case-insensitive duplicate keys at
any mapping level, including duplicates introduced by YAML merges.
Programmatic key normalization also rejects collisions in the mappings it
normalizes. Correct the duplicate rather than relying on last-key-wins.

## Verification

Regression tests cover changes during successful and failed worker execution,
restoration of invalidated inputs, software version changes, destination
collisions, preservation of old outputs, native directory ownership, and
ambiguous YAML/programmatic configuration. Existing seeded golden cases,
serial/parallel and resumed parity, Windows replacement and BMI lifecycle
tests remain applicable.

```bash
python -m pytest tests/test_phase36_run_integrity.py tests/test_phase13_checkpointed_ensembles.py tests/test_phase23_scientific_provenance.py tests/test_windows_checkpoint_publication.py
python -m pytest tests
```
