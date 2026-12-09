# Framework architecture and development

[README](../readme.md) | [Model integration](model_integration.md) | [Study execution](study_execution.md) | [Uncertainty analysis](uncertainty_analysis.md)

The repository separates physical BMP inventories, scientific evaluations and
ensemble analysis. Inventory sources can generate new implementations or read
verified saved ones; the same streaming engine evaluates either source with
independent choices for workers, batching and retention. This guide explains
where those responsibilities live, how state and results move between them,
and where to make and verify a change.
The architecture supports model-agnostic uncertainty analysis while keeping the
bundled annual formulations and their native execution path explicit.

![Framework architecture: A shows the generic inventory and evaluation workflow, B expands the selected scientific implementation, C shows native annual execution and historical readers, and D identifies shared contracts, random streams, provenance and verification.](figures/framework-architecture.svg)

[Open the full-size architecture figure](figures/framework-architecture.svg).
The panel letters and node IDs below match the figure. Labeled arrows describe
runtime data transfers, coordination or reuse; this is an ownership and execution
map, not a complete Python import graph. Panel B expands A4. Panel C is a
separate entry path that reuses the annual scientific engine. Panel D supports
both paths. The scientific ensemble design is illustrated separately in
[uncertainty analysis](uncertainty_analysis.md#framework-summary-figure).

## A. Generic inventory and evaluation workflow

### A1–A2. Prepare inputs and obtain physical inventories

[Study preparation](../src/basin_bmp_sim/config/study.py) validates configuration,
resolves assets, expands inline strategies [Q: what is an inline strategy? can you say without jargon?] and captures the proposed run's
identity [Q: do you mean its unique identifier?]. Strategy settings describe physical implementation [Q: can you link to the section of an documentation that specifies what and how strategy settings are specified by the user in the input files?]; evaluation
settings select scientific assumptions and responses [Q: link to appropriate section of documentation?]; analysis settings define
questions asked of the results [Q: link to appropriate section of the docs?]. Optional utilities, such as
[PLET input preparation](../utils/create_plet_model_inputs.py) and
[parcel connectivity preparation](../utils/create_parcel_down.py), produce input
datasets before execution. They are not required stages of every study.

Each study row [Q:what is a study row?] selects a strategy or an `inventory_source` directory. Generated
and saved inventories enter the same scientific evaluation boundary [Q: I'm not sure what a scientific eval boundary is? Please be specific]. Source
selection [Q: what is source selection?] determines where a physical record comes from; it does not determine
the evaluator [Q: what is an evaluator? this would appear as jargon to first time reader], worker count, batch size or retained result detail.

[`BMPStrategy`](../src/basin_bmp_sim/bmp_generation/strategy.py) prepares
eligibility, selection, design and cost inputs, then generates each inventory
with fresh placement state [Q: what is placement state?]. An inventory records practice types, locations,
physical designs, treated parcels and costs. It does not contain the sampled
scientific performance of those practices. That separation lets the same
implementation be reevaluated under different scientific assumptions.

[`domain.inventory`](../src/basin_bmp_sim/domain/inventory.py) validates the
exchange format [Q: what is an exchange format?]. Landscape and parcel-connectivity contracts preserve the full
modeled domain [Q: what does it mean to preserve the full domain?], including parcels ineligible for BMP placement. Selection
eligibility must not silently remove hydrologically relevant parcels.
[Standalone generation](standalone_generation.md) documents strategies,
sub-parcel features, costs and the inventory schema; [model integration](model_integration.md#python-api-and-planner-defined-inventories)
explains using inventories supplied by a planner or another method.

[`SavedInventorySource`](../src/basin_bmp_sim/outputs/inventory_sources.py)
opens a completed standalone inventory ensemble or the physical inventories
retained in a completed streaming run. It verifies manifests, artifacts,
physical records and their saved landscape snapshot. Its descriptor can be
passed to spawned workers without carrying open files or database connections.
Workers read original IDs, seeds, designs, costs and recorded inventory hashes;
they never regenerate these inventories or reopen historical GIS/cost inputs.
The new evaluator still requires its own declared scientific assets.

A saved streaming source can contain only a retained subset. Selection defaults
to every available physical inventory; explicit IDs must exist. IDs remain
unchanged even when they have gaps. The new run records its selected original
IDs and source identity, protecting scientific seed addressing and comparisons.
See [inventory sources](study_execution.md) for configuration and command examples.

### A3–A4. Cross inventories with scientific parameter sets and replicates

[Evaluation configuration](../src/basin_bmp_sim/config/evaluation.py) identifies
one trusted `module:factory` [Q: what is a factory and what is its purpose?], declared scientific assets, fixed parameters,
metrics and an optional experiment [Q: briefly define before linking to the execution md file]. [Experiment execution](../src/basin_bmp_sim/execution/experiments.py)
realizes parameter sets before scientific evaluation. For a complete experiment,
workload is selected inventories × parameter sets × replicates.

The validated `EvaluationPlan` is passed from configuration to workers without
reinterpreting raw evaluation YAML. Shared
[`iter_evaluation_replicates`](../src/basin_bmp_sim/execution/experiments.py)
constructs replicate seeds and result identities for both streaming and
decoupled execution. It receives a caller-owned evaluator and original inventory
digest; scheduling, cleanup and publication stay with their existing owners.

The [execution gateway](../src/basin_bmp_sim/execution/evaluation.py) calls
`factory(parameters, input_files)` and receives a prepared
`evaluator(inventory, rng)`. Each invocation receives an isolated inventory copy
and its scientific RNG. A parameter set is shared across its inventory/replicate
combinations; a replicate reruns scientific evaluation while that parameter set
and physical inventory remain fixed.

The [public contract](../src/basin_bmp_sim/contracts/evaluation.py) requires
`metric_specs`: names, units, locations, spatial/temporal support and whether a
paired baseline is returned. Results must match those declarations and contain
finite values. Paired change is **scenario minus baseline**; an analysis
objective determines whether an increase or decrease is beneficial. Optional
`evaluate_with_impacts` contributions must reconcile with aggregate changes.

Each study currently uses one evaluation definition. Compare formulations by
reevaluating retained inventories in separate runs or by preparing separate
studies; there is no automatic multiple-factory loop within a study. The
[experimental-design guide](uncertainty_analysis.md) explains these crossed and
nested dimensions and their interpretation.

### A5–A6. Accumulate summaries and persist coherent results

Summary calculations occur during execution as well as afterward.
[Evaluation summaries](../src/basin_bmp_sim/analysis/evaluation_summaries.py) and
[experiment analysis](../src/basin_bmp_sim/analysis/experiment_analysis.py)
summarize decoupled results. [Streaming summaries](../src/basin_bmp_sim/analysis/streaming_summary.py)
update online accumulators as inventories finish. Optional
[attributed trajectories](../src/basin_bmp_sim/analysis/attributed_trajectories.py)
accumulate ordered BMP contributions. These calculations consume validated
responses; they do not execute the scientific model.

Persistence belongs to `outputs`: [inventories](../src/basin_bmp_sim/outputs/inventories.py),
[evaluations](../src/basin_bmp_sim/outputs/evaluations.py),
[studies](../src/basin_bmp_sim/outputs/studies.py), and the
[streaming store](../src/basin_bmp_sim/outputs/stream_store.py). Configuration
snapshots, identities and manifests bind scientific records to their inputs.
A completed manifest is published only after the workflow's completion checks.
Incomplete work remains distinguishable from a completed ensemble.

For streaming, one SQLite transaction commits retained records, accumulator
state and inventory progress together. A failed batch rolls back; resume
recomputes its uncommitted inventories. Changed inputs invalidate the checkpoint.
Retention controls which individual records remain available; online summaries
do not recreate omitted records. See [storage and recovery](study_execution.md#streaming-storage-and-recovery)
for retention choices and recovery limits.

### A7–A8. Analyze completed runs and publish figures

[`analyze_strategies`](../src/basin_bmp_sim/execution/analyze_inventory.py)
loads verified completed outputs and builds a descriptive report using
[strategy comparisons](../src/basin_bmp_sim/analysis/strategy_comparison.py),
metric objectives and ensemble summaries. It rechecks artifact identities before
publication. Reporting can compare distributions, target attainment, costs,
spatial implementation and declared strategy objectives without rerunning
science. It does not infer scientific comparability from matching metric names
or turn stochastic inventories into optimized plans.

Explicitly paired scientific comparisons use
[`compare_matched_evaluations`](../src/basin_bmp_sim/analysis/experiment_analysis.py)
with matched retained records. The strategy-reporting path is descriptive and
does not infer pairing from coincident IDs.

[`inventory_figures`](../src/basin_bmp_sim/analysis/reporting/inventory_figures.py)
renders the report and writes a plot index.
[`report_study`](../src/basin_bmp_sim/execution/study.py) coordinates analysis,
figures and a report manifest tied to the completed study. Available analyses
depend on retained information and the original evaluation declarations.
[Ensemble analysis](ensemble_analysis.md) explains the report fields, figure
families and interpretation of attributed curves.

### A9. Coordinate decoupled and streaming execution

[`run_study`](../src/basin_bmp_sim/execution/study.py) runs strategies
sequentially; streaming parallelism operates within a strategy. The study
coordinator selects the workflow and checks inputs between stages.

| Mode | Execution and ownership |
|---|---|
| Decoupled | [`generate_inventory`](../src/basin_bmp_sim/execution/generate_inventory.py) writes a completed inventory ensemble. [`evaluate_inventory`](../src/basin_bmp_sim/execution/evaluate_inventory.py) evaluates that ensemble serially, preparing one evaluator per parameter set and reusing it across inventories and replicates. |
| Streaming | [`stream_inventory`](../src/basin_bmp_sim/execution/stream_inventory.py) reads or generates inventories, evaluates them and summarizes bounded batches. [`stream_workers`](../src/basin_bmp_sim/execution/stream_workers.py) owns serial or spawned worker sessions, each with an inventory source and one evaluator per parameter set. |

A streaming worker evaluates an inventory's complete parameter-set/replicate
grid. The parent consumes results in requested inventory order and owns summary
updates and SQLite writes. Worker cleanup must finish before final completion
publication. The parent checks the saved source's recorded artifacts at batch
boundaries and before completion, so changed physical inputs cannot silently
join a resumed experiment. Generated streams keep the same input checks and
seed policy. The existing decoupled stage commands remain available; saved
sources use the streaming workflow when workers or resume are required.

`basin-bmp-run` and `basin-bmp-report` expose study orchestration;
the individual generation, evaluation, streaming, analysis and plotting commands
remain available. [Study execution](study_execution.md#individual-commands)
provides their command lines.

## B. Inside a selected scientific implementation

### B1–B2. Prepare once, reuse the evaluator

The bundled factory is
[`science.annual.evaluator:create_evaluator`](../src/basin_bmp_sim/science/annual/evaluator.py).
It reads `input_files.model_config`, applies supported parameter overrides and
prepares scientific inputs through [annual configuration](../src/basin_bmp_sim/config/annual/inputs.py)
and [`PreparedAnnualInputs`](../src/basin_bmp_sim/science/annual/inputs.py).
It prepares science without regenerating inventory placements or costs.
Recognized nested dependencies are discovered by
[`config.annual.assets`](../src/basin_bmp_sim/config/annual/assets.py).

The current bundled factory accepts outer overrides for `bmp_fail_rate` and
`bmp_fail_reduction`, plus the explicit `feedlot_practice_codes` declaration.
Other scientific settings and distributions arrive through the formulation
configuration and input tables. Those distributions can be sampled during a
replicate in either formulation. Describe the scientific meaning of each draw;
its position inside a replicate does not by itself classify it as aleatory.

Preparation may be expensive, so the gateway reuses a prepared evaluator within
its parameter-set lifetime. `open_evaluator` owns optional `close()` calls on
success or later failure, including contract-validation failure. A factory that
raises before returning owns its partial allocation. Reuse permits cached
inputs, but never permits one inventory's mutable scientific state to leak
into another call. See [resource ownership](model_integration.md#resource-ownership-and-state).

### B3–B4. Initialize a fresh realization and apply scientific methods

Every bundled inventory evaluation creates a fresh
[`AnnualScientificContext`](../src/basin_bmp_sim/science/annual/context.py) and
[`AnnualModelRealization`](../src/basin_bmp_sim/science/annual/realization.py).
Prepared inputs are shared; mutable pathway loads, BMP response and AFO
accounting belong to that realization. The evaluator checks that inventory
geometry, landscape and supported practices are compatible with the model.

[Formulation construction](../src/basin_bmp_sim/science/formulations/builder.py)
selects statistical or PLET/RUSLE baseline calculations and configured process
methods. [BMP response](../src/basin_bmp_sim/science/bmp_response/registry.py),
AFO processes, hydrology, sediment, mass accounting and outlet delivery act on
realization state. Loads, efficiency, failure and other supported scientific
draws can therefore vary across replicates while physical implementation stays
fixed. The evaluator translates completed state back into declared metrics and
optional impacts. [Bundled formulations](bundled_models/model_overview.md) and
[BMP simulation](bundled_models/bmp_simulation.md) explain the science and units.

### B5. Integrate another model behind the same boundary

A custom evaluator may use statistical equations, another watershed model or an
external executable. It owns model-specific input translation, execution,
state reset and aggregation to declared responses. It uses B1–B2's public
lifecycle while supplying its own implementation in place of B3–B4's annual
classes. It must explicitly declare scientific assets and use the
supplied RNG consistently with its documented reproducibility policy.
[`reference_backend.inventory_demo`](../src/reference_backend/inventory_demo.py)
is an illustrative integration. Follow [model integration](model_integration.md)
for the supported extension contract.

## C. Native annual execution and historical readers

### C1–C5. Interleave generation and science in the native runner

`basin-bmp-sim` enters [the native CLI](../src/basin_bmp_sim/execution/cli.py),
loads annual configuration and constructs
[`AnnualEnsembleRunner`](../src/basin_bmp_sim/execution/annual/runner.py) (C1).
Each worker's [`AnnualRunCoordinator`](../src/basin_bmp_sim/execution/annual/coordinator.py)
(C2) connects [`AnnualPlacementGenerator`](../src/basin_bmp_sim/execution/annual/generation.py)
and its [placement context](../src/basin_bmp_sim/execution/annual/context.py)
(C3) to the same annual realization engine described in B3–B4 (C4).

This path interleaves placement, scientific response, recovery and cost in the
established native draw order. It stops at configured count/cost limits or
exhausted eligibility. The coordinator becomes unusable after a failed
placement, preventing continued execution or completed replay publication.

[Native output publication](../src/basin_bmp_sim/outputs/native_annual.py) (C5)
writes scenario diagnostics, BMP/parcel summaries and completed replay records;
[annual trajectories](../src/basin_bmp_sim/outputs/annual_trajectories.py) combine
worker records. The runner owns native output publication; the coordinator supplies completed
records. The native runner is separate from the generic study loop.
[Annual execution](bundled_models/annual_execution.md) describes its inputs,
operation order and output conventions.

### C6. Read completed historical annual results separately

[`outputs.annual_ensemble`](../src/basin_bmp_sim/outputs/annual_ensemble.py) and
[`analysis.annual`](../src/basin_bmp_sim/analysis/annual/ensemble_analysis.py)
read completed historical annual result-v2 files. Those files are separate
offline inputs. Neither the current generic study workflow nor the native
annual runner produces them.
[Historical ensemble analysis](bundled_models/ensemble_analysis.md) documents
the supported readers and analysis commands.

## D. Shared contracts, reproducibility and verification

### D1–D3. Preserve meaning across execution paths

| Support | Contributor responsibility |
|---|---|
| D1 — Random-stream identity | [`common.random_streams`](../src/basin_bmp_sim/common/random_streams.py) keys scientific evaluations by experiment identity. Generic physical generation separates placement and cost streams. [`science.random_streams`](../src/basin_bmp_sim/science/random_streams.py) supplies named scopes inside bundled science. Preserve intended sharing and distinctions when adding draws; repeatable keys alone do not establish independence. |
| D2 — Domain and metric contracts | Keep physical structure in `domain` and scientific response declarations in `contracts.evaluation`. Validate supported designs, units, spatial mapping and paired quantities at their owning boundary. |
| D3 — Integrity and publication | [`common.paths`](../src/basin_bmp_sim/common/paths.py) protects inputs from output overlap; [`common.provenance`](../src/basin_bmp_sim/common/provenance.py) fingerprints declared assets and discoverable software; [`common.json_io`](../src/basin_bmp_sim/common/json_io.py) provides finite JSON and publication primitives. Persistence owners decide when artifacts qualify as complete. |

These checks detect persistent changes to declared inputs. Undeclared
transitive dependencies and changes reversed between checks require separate
environment controls. See [run integrity](study_execution.md#run-integrity-and-provenance).

[`artifact_json_bytes`](../src/basin_bmp_sim/common/json_io.py) owns the indented
JSON encoding used by standalone inventory files and generated-stream inventory
hashes. It preserves the existing platform newline convention. Saved inventory
sources retain their producing artifact's recorded digest rather than computing
a different identity from reordered JSON or the current host's line endings.

### D4. Exercise the production paths

[Acceptance](../src/basin_bmp_sim/verification/acceptance.py) probes evaluator
contracts, repetition, inventory isolation and cleanup.
[Portability](../src/basin_bmp_sim/verification/portability.py) exercises serial
and spawned studies, completed resume and reporting. Regression tests cover
additional failures, including interrupted batches and abrupt worker exits.
Verification uses the normal execution boundaries; it does not replace
scientific calibration or establish empirical predictive validity.

Choose regression coverage around the boundary being changed:

- **A2:** verify eligibility, physical dimensions, costs and inventory validity
  independently of any scientific evaluator.
- **B3–B4:** check units, conservation or accounting identities, paired baselines
  and repeated evaluation of the same inventory before changing expected results.
- **A5/A7:** check the meaning of the statistic and agreement between retained
  records and online accumulation when both support the same quantity.
- **A6/A9:** exercise publication and lifecycle failures as well as successful
  execution; confirm that failed work cannot acquire a completed manifest.

## Contributor checks

Install the scientific, plotting and test dependencies and run the regression
suite from the repository root.

```bash
python -m pip install -e ".[native,dev]"
python -m pytest tests
python scripts/check_docstrings.py
```

Every maintained Python module and named function needs a NumPy-style
docstring, including private and nested helpers, methods, scripts and tests.
Use a concise purpose statement, document arguments under `Parameters`, and
describe returned or yielded values under `Returns` or `Yields`. Record units,
array dimensions, side effects and raised exceptions where they are part of
the contract. Methods can omit `self` and `cls`; standalone functions should
document explicit context arguments.

The documentation check parses source without importing it. It checks coverage,
parameter names against signatures, and the structure of parameter/result
entries; reviewers still need to verify scientific meaning and prose accuracy.
It also runs through `tests/test_docstring_coverage.py`. To check a subset, use
`python scripts/check_docstrings.py src/basin_bmp_sim/science`.

For changes confined to the model-independent workflow, a lighter environment
supports these focused checks.

```bash
python -m pip install -e ".[dev,reporting]"
python -m pytest tests/test_standalone_generation.py tests/test_inventory_evaluation.py tests/test_study.py tests/test_model_independent_core.py
```

With `.[native,dev]`, check shipped documentation/examples and water-quality
integration explicitly.

```bash
python -m pytest scripts/test_documentation.py
python -m pytest scripts/test_water_quality_integration.py
```

A specific annual parameterization can be checked with the single-realization
test. Set `BASIN_BMP_PORTABILITY_STUDY` to a streaming study YAML before invoking
the two-worker configuration test. A skipped test leaves that study unverified.

```bash
python -m pytest tests_cfg/test_user_config_integration.py --model-config examples/east_fork/plet_rusle/deterministic/formulation.yaml
python -m pytest tests_cfg/test_study_spawn_integration.py
```

Changes to predictions also need review of scientific assumptions, units and
calibration. For scaling measurements, fix the workload, retention and batch
size while varying workers. Record total evaluations, formulation, environment,
elapsed time, peak memory including workers, SQLite size and total output size.

## Package verification

Build a wheel, install it in a fresh environment outside the checkout and check
its dependencies. Replace the wheel path below with the actual build artifact.

```bash
python -m pip wheel --no-deps -w dist .
python -m pip install "/path/to/dist/basin_bmp_sim-0.1.0-py3-none-any.whl[reporting]"
python -m pip check
python -m pip show -f basin-bmp-sim
```

Confirm that the wheel includes `reference_backend/inventory_demo.py`, the
bundled manure excretion reference CSV and the license. Copy
`examples/independent` into an otherwise fresh working directory and exercise
the installed commands:

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent
basin-bmp-report outputs/independent
```

Check completion in `study_manifest.json` and `report/report_manifest.json`.
The manually triggered [dependency workflow](../.github/workflows/dependency-verification.yml)
runs regression/documentation checks and installed core-wheel workflows on
Linux and Windows.

## Release evidence

Collect evidence on actual Windows and Linux hosts using matching framework,
evaluator and study inputs. The independent example requires `.[dev,reporting]`;
other evaluators also require their scientific dependencies.

```bash
python -m basin_bmp_sim.verification.local_verification examples/independent/study.yaml evidence --workers 2
```

The collector writes `acceptance.json` and the current host's `windows.json` or
`linux.json`. It does not silently reduce the configured workload. Use a small
streaming study with at least two selected inventories per strategy,
`batch_size >= 2` and 2–64 workers for portability checks. Acceptance probes the
first two selected inventories for every strategy/parameter set using replicate
1, including repeated and fresh-instance evaluations and a caller-failure
cleanup case. Portability compares serial/spawned scientific summaries and all
retained records, then checks completed resume and reporting.

Place both hosts' reports together and review them:

```bash
python -m basin_bmp_sim.verification.release_gate --acceptance evidence/acceptance.json --windows evidence/windows.json --linux evidence/linux.json --report evidence/readiness.json --require-ready
```

A complete review returns `ready_for_architecture_release_review`; missing
evidence produces `pending_evidence`. `--require-ready` makes a pending review
exit nonzero. Invalid or incompatible supplied evidence fails validation.

The [version-5 evidence contract](../src/basin_bmp_sim/verification/report_contract.py)
binds reports to configuration, declared scientific inputs, the evaluator
contract, framework source and the selected factory's entrypoint source.
[Identity construction](../src/basin_bmp_sim/verification/release_evidence.py)
normalizes text line endings and excludes checkout locations; absolute paths
written into configuration remain content. Scientific assets retain byte
identity. Each operating system compares against its own serial run;
cross-platform floating-point byte equality is not required.

Reports are unsigned local evidence. Confirm their origins, regenerate stale
reports and review the recorded limitations. Report publication is atomic per
file, not for the whole bundle. A completed-resume check does not establish
recovery from every interrupted external model. Place programmatic spawning
calls inside an `if __name__ == "__main__":` guard in an importable script.

## Migration and compatibility

Use the ownership map and linked source modules for current imports. The former
`implementation` and `interfaces` packages have no forwarding stubs. The
canonical bundled factory is
`basin_bmp_sim.science.annual.evaluator:create_evaluator`; general integrations
use `contracts.evaluation`. Distribution and import names remain `basin-bmp-sim`
and `basin_bmp_sim`.

Reinstall after source updates. Source content contributes to execution
fingerprints: finish partial work in its original environment or start a new
output directory. Preserve recorded hashes. Compatible completed artifacts
remain readable through their versioned readers. Retired selected-backend/BMI
options and partial checkpoints do not select a maintained execution path;
see [historical migration](bundled_models/annual_execution.md#historical-workflow-migration).

### Replay compatibility and random sequences

Annual replay remains schema 1 and retains completed designs, response draws,
failures, recovery gains and costs. `BMPResponseInputs` represents a pending
scientific operation; `PlacementReplayRecord` and `AnnualReplayRecord` retain
completed native realizations. Physical inventories instead support repeated
scientific evaluation.

Native runs use 32-bit child-state seeds and one interleaved worker RNG;
independent evaluation separates physical and scientific seeds; historical
selected ensembles used 64-bit child seeds. Equal root seeds across these
paths do not imply identical realizations. Replay requires the original inputs,
formulation, seed and compatible execution settings. The Python API
`outputs.annual_ensemble.export_ensemble_replays` extracts historical replay
records; it is not a replacement exporter CLI. See
[native replay](bundled_models/annual_execution.md#native-replay) before reusing
those records.
