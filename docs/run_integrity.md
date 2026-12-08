# Run integrity and reproducibility

[Documentation index](index.md)

## Independent generation and evaluation

Use new or empty output directories that do not overlap input paths. Keep the source strategy, landscape and ID mapping, scientific code, input data, configuration, seeds, and software environment immutable while running. The generator writes its strategy, physical inventory records and a manifest containing content hashes. For [GeoPackage sources](gis_workflow.md), it also records the database hash and saves a self-contained resolved strategy, rejects active journals and checks for source changes before completion. The evaluator requires a complete inventory manifest with the expected inventory files and matching hashes. It records its own configuration, declared model assets, factory identity when discoverable, software information, input manifest hash, evaluation IDs/seeds and output hashes.

Use only complete runs for ensemble analysis. Check `run_manifest.json` for `status: complete`, verify the recorded hashes before using transferred or archived outputs, and retain the manifest alongside the files. Rerun an interrupted decoupled generation or evaluation in a fresh output directory. Streaming studies support checkpoint resume as described below. A native annual replay is a different artifact.

## Scientific provenance

Declare external evaluators' supporting files or directories in `input_files`. The bundled annual evaluator discovers scientific files from the referenced formulation YAML; declared and discovered inputs are fingerprinted. Paths are relative to the original evaluation configuration. Retain that original layout or explicitly update paths for a new run. Archive code and transitive dependencies, external executables, their versions, and environment lock information as applicable. Fingerprinting does not cover every dependency or undeclared external data source, nor detect edits that are made and reversed between checks. It is not a filesystem snapshot. Use trusted evaluator factories because they execute Python in the current process.

Record all assumptions, metric definitions, model versions, experiment design, shared sampling scopes and parameter classifications. Reusing a seed is not sufficient when code, inputs or RNG policies differ. Reusing physical inventories across model evaluations fixes the physical experimental input but does not guarantee common environmental forcing.

## Streaming studies and native annual execution

The streaming workflow supports verified batch resume and retention policies;
see [streaming execution](streaming_execution.md). The disk generation/evaluation
workflow described above does not provide resume.

The bundled native annual runner has its own output reservation and replay
format and requires a fresh output directory. See [native annual run integrity](bundled_models/run_integrity.md).
Historical selected-backend checkpoints cannot be resumed by the current study
workflow. Completed historical annual result-v2 files remain readable.
