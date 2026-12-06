# Framework architecture

[Documentation index](index.md) | [Terminology reference](terminology.md)

The framework separates physical BMP generation, scientific evaluation and
analysis. Its core scientific input is a validated physical inventory. A model
integration interprets that inventory and returns declared numerical responses.
The framework executes that integration through a Python callable; it does not
require BMI, a model time loop, a numerical-variable server or a particular
scientific formulation.

## Study and execution boundaries

A study compares implementation strategies using one shared evaluation
definition. `basin-bmp-run` runs the configured ensemble;
`basin-bmp-report` verifies completed outputs, performs analyses and renders
applicable figures. These commands coordinate the same components exposed by
[the advanced commands](advanced_commands.md).

```mermaid
flowchart TD
    S["Study configuration"] --> G["Physical BMP generation"]
    S --> E["Scientific evaluator"]
    P["Strategy and landscape inputs"] --> G
    F["Formulation and parameterization"] --> E
    G --> I["Physical inventory"]
    I --> E
    I --> A["Ensemble and decision analysis"]
    E --> A
    A --> R["Reports and figures"]
```

A decoupled study retains generated inventories and evaluated results in
separate ensembles. A streaming study generates and evaluates bounded batches.
Both use the same inventory and response contracts. The lower-level commands
also support physical generation and cost/occurrence analysis without a
scientific evaluator.

## Responsibilities and canonical owners

Paths in this table are relative to `basin_bmp_sim`.

| Owner | Responsibility |
|---|---|
| `bmp_generation.strategy.BMPStrategy` | Validate a physical strategy and generate each inventory with fresh realization state. |
| `bmp_generation.eligibility`, `selection`, `designs`, `costs` | Physical host/practice eligibility, placement, dimensions and cost rules. |
| `config.strategy`, `config.parcel_source` | Resolve physical strategy assets and costs, and read parcel attributes, eligibility, weights and downstream IDs from the GeoPackage. |
| `config.parcel_geometry` | Read parcel features by ID, clip them to the study domain and measure area and perimeter. Strategy inputs can also specify a projected CRS for measurement. |
| `domain.parcel_graph` | Build immediate upstream indices from downstream links and traverse wetland catchments in distance and parcel-ID order. |
| `domain.inventory`, `domain.landscape`, `domain.placement` | Physical exchange contracts, landscape identity and placement/design value records. |
| `config.evaluation`, `config.analysis`, `config.experiments` | Parse evaluation, analysis and controlled-experiment definitions without running a model. |
| `contracts.evaluation` | Evaluator protocol, metric declarations and pure response/attribution validation. |
| `execution.evaluation` | Load a selected factory, own its prepared lifetime, invoke it with a supplied RNG and assemble validated results. |
| `execution.experiments`, `common.random_streams` | Parameter-set realization, scientific repetition and stable seed derivation. |
| `config.study.prepare_study` | Expand strategies, validate options and fingerprint the configuration, assets and software for a proposed run. |
| `execution.study` | Run or resume each strategy, publish the completed study manifest and coordinate reporting. |
| `outputs.studies` | Write or reopen a study checkpoint, verify saved configuration snapshots and child manifest hashes, and publish study and report manifests. |
| `execution.generate_inventory`, `evaluate_inventory`, `stream_inventory` | Coordinate generation, evaluation and streaming. The streaming command checks live inputs at batch boundaries and accumulates results in inventory order. |
| `execution.stream_workers` | Prepare evaluators per parameter set, run serial or spawned worker sessions, and close them before a study strategy completes. |
| `outputs.stream_store` | Commit streaming progress, summary state and retained rows in one SQLite transaction per batch. Publish the completed run after worker cleanup. |
| `outputs.inventories` | Write and verify physical inventories, strategy snapshots and optional placement and treatment CSVs. |
| `outputs.evaluations` | Write and verify evaluation records, the evaluation configuration, summary and completed manifest for ordinary and crossed experiments. |
| `outputs.streaming` | Verify completed streaming runs and read retained inventories, evaluations and summaries. |
| `common.provenance` | Shared input/software fingerprints and file integrity primitives. |
| `config.annual.assets` | Discover known nested dependencies of the bundled annual formulation without invoking its evaluator. |
| `config.annual.inputs` | Load validated annual inputs for the native runner or a fixed-inventory evaluator. The native runner also requests physical selection and cost inputs. |
| `config.annual.spatial`, `scopes`, `delivery` | Prepare the modeled parcel network, resolve parcel/HUC/domain input values, and assign delivery ratios to parcel–outlet pairs. |
| `analysis.objectives` | Validate metric, location and quantity choices, test inclusive thresholds and orient changes toward the specified benefit. |
| `analysis.strategy_comparison` | Assemble decision-report rows from verified data and classify strategies on the cost and environmental objectives. |
| `analysis.evaluation_summaries`, `analysis.decision_support` | Summarize declared metric responses, practice deployment, target attainment and budget feasibility from retained records. |
| `analysis.attributed_trajectories`, `analysis.attributed_response_grids` | Accumulate evaluator-supplied changes in placement order and summarize those paths at count or cost thresholds. |
| `analysis.experiment_analysis` | Summarize crossed inventory, parameter-set and replicate results and compare paired evaluations. |
| `analysis.streaming_summary` | Accumulate decision and metric summaries as evaluations finish. |
| `analysis.reporting` | All plot renderers and plot indexes. CLI orchestration remains in `execution`. |
| `analysis.annual`, `outputs.annual_ensemble`, `outputs.annual_trajectories` | Analyze/read completed annual results and maintain their persisted formats. |
| `science.formulations` | Supported annual formulation definitions, registry and method-plan construction. |
| `science.annual` | Annual preparation, scientific state, sequential effects/accounting and fixed-inventory evaluation. |
| `science.bmp_response` | Draw efficiencies and failures, resolve each practice family's response method, and apply its effects to annual pathway loads. |
| `execution.annual` | Optional native annual runner and direct placement/science/cost orchestration. |
| `outputs.native_annual` | Reserve the native run directory, write each scenario’s replay and diagnostic tables, and publish the run manifest. |
| `outputs.annual_replay` | Versioned completed records for exact annual replay. |
| `verification` | Software acceptance, process portability and release evidence for the maintained workflows. |

The `implementation` and `interfaces` packages have been removed. General
physical generation has no dependency on annual science. The independent
execution path imports the bundled scientific implementation only when that
evaluator is selected. `reference_backend.inventory_demo` demonstrates the
factory/callable contract without importing the framework; its illustrative
calculation is not a validated environmental formulation.

## What a scientific model integration must provide

A configured `factory(parameters, input_files)` returns an evaluator. The
framework invokes `evaluator(inventory, rng)` once for each requested scientific
evaluation. A plain function is sufficient. The evaluator declares
`metric_specs`: response names, units, spatial support, location IDs, temporal
support and whether the results include a paired baseline. Those declarations
must agree with the evaluation configuration and actual results.

The evaluator owns translation from physical BMP records into its model inputs,
model execution, spatial aggregation and metric extraction. It can call a
Python library or launch an external program. A resource-owning evaluator can
provide `close()`; it must reset mutable scientific state for every evaluation.
A factory that fails before returning must clean up its own partial allocation.
The framework closes a returned evaluator after success or a later validation
or evaluation failure.

If individual BMP attribution is requested, the evaluator also implements
`evaluate_with_impacts`. Its ordered, signed contributions must reconcile with
the paired aggregate change. Declaring aggregate metrics alone does not imply
support for attribution. For an expensive external solver, explicitly rerunning
successively larger inventory prefixes is one possible attribution procedure;
its computational cost and ordering assumptions belong in the integration's
scientific documentation. See [model integration](model_integration.md),
[attribution](graphical_reporting.md) and [the response
contract](inventory_evaluation.md).

This contract makes execution model agnostic at the inventory/result boundary.
It does not make every physical design scientifically meaningful to every
model. An integration must reject unsupported practices, dimensions, spatial
mappings or requested outputs. Compatible units and labels do not establish
scientific comparability.

## Configuration, assets and provenance

A study separates physical alternatives and execution settings from the
scientific evaluation definition. It accepts strategy YAML files or expands
inline strategies using `strategy_defaults`. Those defaults are shallow
replacements; expanded strategies are retained under `strategy_configs/`.
Physical preparation resolves landscape and cost inputs without sampling
scientific responses.

For the bundled annual evaluator,
`input_files.model_config` points to its formulation YAML. The canonical
`basin_bmp_sim.science.annual.evaluator:create_evaluator` factory receives known
nested scientific assets discovered by `config.annual.assets`. Other evaluator
factories explicitly declare their complete input files/directories. Discovery
does not execute arbitrary factories. Generic provenance records protected
inputs, framework source/data and runtime versions. See [study
configuration](study_execution.md#configuration-roles-and-terminology) and
[run integrity](run_integrity.md).

## State ownership and reproducibility

A `BMPStrategy` owns prepared physical inputs. Each generation call creates
fresh stochastic state, with separate physical and economic streams.
Independent evaluation has its own seed domain derived from the evaluation
base seed and inventory identity. Controlled experiments additionally key
parameter sets and repetitions. The prepared evaluator is reused per parameter
set in serial execution and per parameter set within each streaming worker;
scientific state must therefore be reset per call. Each call receives an
isolated inventory copy, and results are validated before publication.

Standalone generation and decoupled evaluation are serial. The [streaming
runner](streaming_execution.md) supports independent worker processes, stable
reduction order and coordinated checkpoint/retention updates. It waits for
worker cleanup before publishing completion. Summary-only retention cannot
supply observations or statistics that were not retained.

The native annual runner deliberately preserves a different historical random
sequence. Physical selection, scientific response, design, recovery and cost
share one ordered worker RNG. The two workflows reuse scientific kernels but
are different experiments: equal root seeds do not imply equal inventories or
scientific draws across them. The independent annual evaluator uses named
scientific streams for controlled comparisons. See [native annual
architecture](bundled_models/framework_architecture.md).

## Optional native annual execution

`basin-bmp-sim` retains the native annual YAML workflow and detailed diagnostic
outputs. `execution.annual.coordinator.AnnualRunCoordinator` directly coordinates
`AnnualPlacementGenerator` and `AnnualModelRealization`. There is no BMI array
exchange, logical clock or numerical RNG-state transport. The coordinator is
specific to the bundled annual formulations; new external integrations use
the whole-inventory evaluator contract.

The native path applies each BMP to the remaining scientific state. Its current
selector uses configured weights and eligibility, and the runner stops on
count, cumulative cost or exhausted eligibility. This is sequential scientific
evaluation, not an automatic benefit-maximizing or scientific-feedback selection
policy. Such a policy would require an explicit extension.

`BMPResponseInputs` describes the pending scientific operation, with no cost.
`PlacementReplayRecord` and `AnnualReplayRecord` persist completed physical
choices and scientific draws. Replay also needs the original inputs, seed and
formulation; it does not replace a physical inventory or a full scientific
snapshot. The existing version-1 replay fields and native output filenames
remain unchanged. See [annual execution](bundled_models/annual_execution.md).

## Remaining boundaries and extension work

The annual evaluator prepares its full parcel domain and scientific lookup tables
once per parameter set. The native runner prepares parcel-selection weights,
practice probabilities and costs separately. Each scientific realization owns
the evolving pathway loads and AFO records used by response and reporting. See the
[bundled model architecture](bundled_models/framework_architecture.md#native-state-and-execution-order)
for input ownership and draw order.

Physical generation supports the declared design families and feature records;
it does not expose arbitrary design plugins through YAML. A formulation
comparison requires separate evaluations of retained inventories or separate
studies; a study does not automatically enumerate formulations. Scientific
process alternatives in the bundled formulations remain governed by their
method registries and required-input checks.

Source moves alter execution fingerprints. Start new output directories after
updating; preserve provenance when analyzing compatible completed outputs.
Retired selected-backend commands, BMI adapters and their checkpoints are not
maintained execution interfaces. The annual result readers remain available
for existing completed JSON results. Current software verification evidence
must be generated for the maintained workflows, separately from empirical
scientific validation.
