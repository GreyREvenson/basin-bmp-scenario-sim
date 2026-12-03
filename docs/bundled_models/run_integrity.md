# Native annual run integrity

[Documentation index](../index.md) | [Annual execution](annual_execution.md) | [Study run integrity](../run_integrity.md)

The native annual runner protects its output directory and records completed
scientific files. The primary study workflow has its own streaming checkpoint
and provenance rules. Neither mechanism establishes scientific validity.

## Native output ownership

`basin-bmp-sim` requires a new or empty output directory. It checks the path
before opening its log, and `AnnualEnsembleRunner` reserves the directory with
`run_manifest.json` before writing realizations. Programmatic callers may have
created `log.txt` first; other preexisting entries are rejected. The manifest
remains `incomplete` if execution fails and becomes `complete` after all
realizations and trajectory outputs have been collected. Its scientific file
inventory excludes the manifest itself and subsequent CLI plots.

Native annual runs have no checkpoint resume or automatic overwrite mode.
Use a fresh output directory for a rerun or replay. Avoid concurrent jobs
writing the same directory. Replays require the original scientific inputs,
configuration and matching realization seed schedule; the replay is not a
complete scientific-state snapshot.

Resolved output paths must not overlap declared scientific inputs. SQLite and
GeoPackage companion names are protected along with their main databases.
Before reading an input database, checkpoint and close its writers: a nonempty
`-wal` or `-journal` can contain committed data absent from the main file.
Attribute readers use read-only connections and close them explicitly. Do not
delete a journal to bypass an integrity error.

## Primary study fingerprints and resume

For new resumable ensembles, use `basin-bmp-run` with the streaming workflow.
Its manifests record the configuration, declared and discovered assets,
selected evaluator source when discoverable, installed framework source/data,
selected runtime versions and completed artifact identities. Resume verifies
that identity and the committed batches. An input change detected during a run
invalidates its checkpoint even if the original file is later restored. See
[streaming execution](../streaming_execution.md) for retention, locks and resume.

The old selected-backend checkpoint runner has been removed. Its checkpoint
directories cannot be resumed by a study. Saved complete annual result-v2 files
remain available for [offline analysis](ensemble_analysis.md).

Fingerprints are content checks, not filesystem snapshots. They cannot detect
changes restored between checks, and they do not comprehensively identify
undeclared third-party files, native library contents, remote state or operating
system settings. Declare external scientific assets in `input_files`, retain
an environment specification, and keep inputs and source immutable during a
run. Source discovery does not execute a selected factory or its parent
packages; dynamically imported source may need an explicit declaration.

## Configuration and publication

The safe YAML loader rejects duplicate keys, including duplicates introduced
by YAML merges. Native case-insensitive normalization also rejects equivalent
spellings in its own namespaces. Generic scientific identifiers remain
case-sensitive according to their contracts.

Evaluation configuration is parsed once by `config.evaluation.parse_evaluation`
for standalone, streaming and study execution. Invalid evaluation schemas,
metrics, seeds and experiment definitions fail during preparation, before a
study output directory is reserved.

Shared JSON publication uses unique temporary files in the destination
directory and bounded retries for transient Windows replacement failures.
Errors after the retry limit are reported; the old file is preserved when
replacement has not succeeded. This mechanism does not make several separate
output files an atomic transaction.

## Relevant software checks

```bash
python -m pytest tests/test_phase60_annual_execution.py tests/test_annual_input_provenance.py tests/test_phase36_run_integrity.py tests/test_phase38_release_audit.py tests/test_atomic_publication.py tests/test_evaluation_preparation.py
```

These cover scientific execution order and replay, direct-state validation,
input changes and output collisions, SQLite/WAL handling, and bounded Windows
publication behavior. Simulated Windows exceptions do not substitute for an
actual Windows execution. See [developer verification](../release_verification.md)
for real study portability evidence.
