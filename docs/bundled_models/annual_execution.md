# Annual execution and replay

[Documentation index](../index.md) | [Annual architecture](framework_architecture.md) | [Model integration](../model_integration.md)

The primary study workflow remains two commands:

```bash
basin-bmp-run examples/east_fork/plet_rusle/stochastic/study.yaml outputs/plet_stochastic
basin-bmp-report outputs/plet_stochastic
```

Those commands generate physical inventories, execute the configured evaluator
and produce applicable analyses/figures. The bundled annual evaluator is
`basin_bmp_sim.science.annual.evaluator:create_evaluator`.
[East Fork inputs](../../examples/east_fork/readme.md) provide one self-contained
set for each model formulation and deterministic/stochastic parameterization.
Install the optional annual dependencies with
`python -m pip install -e ".[native]"`.

## Optional native annual workflow

The native command retains sequential annual execution and its detailed
scientific diagnostics. It calls the native generator and scientific
realization directly. No BMI implementation or startup/selection JSON is needed.
For example, from the repository root:

```bash
basin-bmp-sim examples/east_fork/statistical/deterministic/formulation.yaml --outputs outputs/native_statistical --seed 42
```

This uses native execution settings such as `n_scenarios`, `parallel`,
`bmp_limit_n` and `bmp_limit_usd` in that YAML. It does not expand the strategies
or scientific experiment in `study.yaml`/`evaluation.yaml`. The example
formulation files retain the native selection and execution fields needed by
this optional path. A general evaluator's formulation file need not contain
those native fields.

Use a fresh output directory. Native output includes `run_manifest.json`,
per-realization BMP and parcel Parquet tables, canonical metrics, trajectories,
applicable load/AFO diagnostics and saved `scenario_definitions/sN.json` files.
The CLI also renders its native summary plots after the scientific run. See
[input/output reference](input_output_reference.md) and
[run integrity](run_integrity.md).

The native runner applies BMPs one at a time to remaining loads. Selection is
based on configured weights/eligibility and stopping limits. It is not an
automatic scientific-benefit optimizer. Count/cost stopping is checked before
the next placement; an already applied placement can take cumulative cost past
a configured budget. That established native policy is unchanged.

## Replay a completed native realization set

Keep the original formulation, parameterization, input files, random seed,
realization count and stopping settings. Give the replay command a new output
directory:

```bash
basin-bmp-sim examples/east_fork/statistical/deterministic/formulation.yaml --outputs outputs/native_statistical_replay --seed 42 --scenario-replay-dir outputs/native_statistical/scenario_definitions
```

The runner loads every expected replay before launching workers. Missing
records do not cause silent regeneration. Domain order, identity, seed,
formulation mode and placement data are validated. The replay reuses physical
selection/design and scientific efficiency, failure, recovery and cost values.
Baseline scientific state is still initialized from the original scientific
inputs and seed.

`AnnualReplayRecord` and `PlacementReplayRecord` in `outputs.annual_replay` are
completed records. Their existing version-1 JSON fields, including
`scenario_id`, are unchanged. The pending scientific request is the separate
`BMPResponseInputs` type; it has no cost and is not a persistence format.
Saving or collecting completed replay records does not make new random draws.
Replay is not guaranteed across model formulations or changed scientific
inputs. It is also distinct from evaluating the same physical inventory under
new scientific assumptions.

## Random sequences and comparisons

The native runner preserves its historical `SeedSequence` child-state seed
schedule using 32-bit child values and a sequential worker RNG. The coordinator
shares that RNG between placement and scientific contexts so draws occur in
this order: baseline, selection, efficiency/failure, design, scientific
response/recovery, cost. Scientific accounting follows without another cost
draw.

The independent workflow has separate physical/economic and evaluation seed
domains; its annual evaluator uses named scientific streams. Scientific
parameter sets and repetitions are separately identified in controlled
experiments. Equal root seeds across native and independent execution do not
establish identical inventories or scientific draws. Compare a workflow against
its own recorded seed policy, inputs and outputs. See
[reproducibility](reproducibility_validation.md) and
[uncertainty experiments](../uncertainty_experiments.md).

## Migrating from the removed annual backend interface

The former selected-backend execution route, BMI adapters, startup manifests,
array exchanges and public BMI schema are retired. These options are recognized
only to report a migration error: `--backend-selection`, `--coupled-result`,
`--analysis-config`, `--analysis-result`, `--input-trace-result`,
`--input-ledger-result` and `--confirm-external-independent-draws`.

For a new external model integration:

1. Implement a factory returning `evaluator(inventory, rng)`.
2. Declare exact `metric_specs`, including units and spatial/temporal support.
3. Translate the physical inventory into the external model's inputs, execute
   it, and extract those metrics. Reset scientific state per evaluation.
4. Supply `close()` if the prepared evaluator owns resources, and
   `evaluate_with_impacts()` only if it supports reconciled per-BMP attribution.
5. Select the factory in `evaluation.yaml` and run/report a study.

An old `initialize/apply_bmp/complete_bmp/snapshot` backend is not automatically
converted to this contract. Scientific translation and execution must be
implemented for that model. The general runner does not require annual
pollutant/pathway arrays or time stepping. See
[model integration](../model_integration.md).

Previously completed annual ensemble JSON remains readable through
`outputs.annual_ensemble` and the tools under `analysis.annual`. For example:

```bash
python -m basin_bmp_sim.analysis.annual.ensemble_analysis existing_ensemble.json analysis.yaml analysis.json
```

This is analysis of a retained result, not a replacement selected-backend
executor. The Python helper
`outputs.annual_ensemble.export_ensemble_replays(result_file, output_dir)` can
extract the recorded version-1 replays without overwriting existing files.
It has no command-line entry point. Historical selected ensembles used a
64-bit child-seed schedule and may have different IDs or scientific providers;
exporting their records does not make them compatible with the native YAML
runner's 32-bit schedule. Preserve their original provider/input/seed meaning.

Partial selected-backend checkpoints cannot resume through the new workflow.
For any maintained workflow, changed framework sources also change provenance
fingerprints: finish partial work with its original environment or start a new
output directory. Preserve original hashes when reading completed results.
Regenerate current software acceptance/portability/release evidence as
specified in [release verification](release_verification.md); old BMI evidence
does not verify the current route.
