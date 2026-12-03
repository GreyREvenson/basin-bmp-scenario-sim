# Framework architecture

[Documentation index](index.md) | [Terminology reference](terminology.md)

Developed for water-quality management, the framework separates physical BMP implementation from scientific evaluation and decision analysis. The core experimental object is a validated physical inventory (`domain.inventory`). The physical generator does not import scientific models; independent evaluators consume that inventory contract without owning placement decisions. Scientific evaluators define response metrics and calculations.

## Study and execution boundaries

A study coordinates implementation strategies that share one evaluation definition. `basin-bmp-run` executes the configured strategies; `basin-bmp-report` verifies completed outputs, analyzes them and produces applicable figures. The study layer calls the same generation, evaluation, streaming, analysis and plotting components exposed by the [advanced commands](advanced_commands.md).

```mermaid
flowchart TD
    S["Study configuration"] --> G["Physical inventory generation"]
    S --> E["Scientific evaluation"]
    P["Strategy and landscape inputs"] --> G
    F["Formulation, parameterization and experiment"] --> E
    G --> I["Physical inventory contract"]
    I --> E
    I --> A["Ensemble and decision analysis"]
    E --> A
    A --> R["Reports and figures"]
```

The diagram shows data responsibilities. In a decoupled study, generation and evaluation publish separate retained ensembles. In a streaming study, inventories are generated and evaluated in bounded batches. Both paths use the same physical inventory and scientific response contracts. Generation and physical/cost analysis are also available without a scientific evaluator through the lower-level commands.

## Responsibilities and canonical modules

| Module (under `basin_bmp_sim`) | Responsibility |
|---|---|
| `implementation.strategy` | Prepare an `ImplementationStrategy` and generate physical inventories using fresh realization state. |
| `implementation.strategy_inputs`, `implementation.parcel_source` | Resolve strategy assets, component costs, GeoPackage attributes and optional projected geometry into the physical strategy. |
| `implementation.eligibility`, `placement_selection`, `bmp_designs`, `costs` | Physical placement, design and cost rules shared where appropriate by independent and coupled execution. |
| `domain.inventory`, `domain.landscape` | Validate the model-independent physical exchange record and landscape identity. |
| `domain.statistics_validation`, `domain.cost_tables`, `common` | Numeric validation, distributions, shared input/output and path safety. |
| `contracts.evaluation` | Public evaluator protocol, metric declarations and pure response/impact validation. |
| `execution.evaluation` | Factory loading, prepared-evaluator lifetime, seeded invocation and validated result assembly shared by disk and streaming execution. |
| `interfaces.uncertainty` | Experiment definitions, outer parameter draws and keyed RNG helpers. |
| `execution.study` | Expand study strategies, coordinate execution, verify study manifests, and invoke analysis and reporting. |
| `execution.generate_inventory`, `evaluate_inventory`, `stream_inventory` | File orchestration, seed policies, run lifecycle, content verification and optional streaming checkpoints. |
| `execution.inventory_artifacts`, `execution.analyze_inventory` | Verified completed-run ingestion and model-independent strategy reports. |
| `analysis` | Response summaries, descriptive uncertainty partitions, physical occurrence frequencies, joint attainment, cost effectiveness and non-dominance. |
| `analysis.reporting` | All figure renderers and plot indexes: independent inventory results and annual trajectory, comparison and uncertainty outputs. Study and inventory-plot CLI handling remains in the execution layer. |
| `analysis.annual.bmp_summaries` | Numerical reductions and per-practice summaries for native annual results. |
| `outputs.annual_trajectories` | Validate, collect, read and write persisted annual trajectory records. |
| `verification` | Contract acceptance, process portability and release-evidence checks for the current annual execution route. |
| `config.annual.assets` | Discover nested scientific assets for the bundled annual evaluator before execution. |
| `execution.input_provenance` | Resolve declared inputs, delegate bundled asset discovery, and record input and software fingerprints. |
| `science.formulations` | Supported model-formulation registry, method-plan construction and bundled annual scientific assembly. |
| `science.annual.evaluator` | Physical-to-scientific interpretation and result extraction for the bundled annual formulations. |

`reference_backend.inventory_demo` demonstrates the evaluator factory contract without framework imports. It is an illustrative calculation, not scientific validation. Core installation requires NumPy, pandas and PyYAML. The independent execution path does not import native science, native configuration or BMI components unless the selected evaluator needs them. `science.annual.evaluator` is the optional integration with the bundled annual water-quality formulations. Its former `interfaces.annual_inventory_evaluator` path forwards to the same implementation during migration. Figure dependencies are optional for the independent workflow.

## Configuration and provenance

A study separates alternatives and execution settings from the scientific evaluation definition. It accepts reusable strategy YAML files or expands inline strategies using `strategy_defaults`. Inline defaults are shallow replacements, and expanded strategy files are retained under `strategy_configs/`. The physical resolver reads the landscape and optional `cost_table`; it does not sample scientific responses.

The bundled annual evaluator's `input_files.model_config` points to a formulation YAML. `config.annual.assets` discovers that formulation's scientific dependencies; generic provenance fingerprints them together with declared assets. Both the canonical and forwarding annual factory paths receive the same discovery. External evaluators declare their files and directories explicitly; discovery does not import arbitrary user factories. Path and content checks protect scientific inputs and output directories; provenance also includes installed framework source and runtime versions. See [study configuration](study_execution.md#configuration-roles-and-terminology) and [run integrity](run_integrity.md).

## State ownership and reproducibility

An implementation strategy owns prepared physical inputs; each generation call creates fresh stochastic state. Physical placement/design and cost streams are separate. Independent evaluation has its own seed domain, derived from the evaluation base seed and inventory ID; a controlled experiment derives additional keys for outer parameter sets and repetitions. The factory is instantiated once per parameter set in the serial evaluator and once per parameter set within each streaming worker process. It must reset mutable scientific state for each evaluation. A fresh inventory copy is supplied to the callable, and model responses are validated before publication.

Both workflows use `execution.evaluation.open_evaluator` for preparation and
cleanup. Resource-owning evaluators provide `close()`; plain functions need no
artificial method. Successful preparation followed by validation/evaluation
failure still closes the returned evaluator. A factory must clean up its own
allocations if it fails before returning. The streaming parent stops its
long-lived worker sessions and observes their completion, including cleanup
failures, before publishing a complete run.

The standalone generation and decoupled evaluation runners are serial. The [streaming runner](streaming_execution.md) supports independent worker processes; the parent reduces results in stable order and commits statistics and optional records together. Streaming retention controls whether full records, scalar responses or only accumulated summaries are retained. Summary-only output cannot answer questions that require observations or statistics not retained during execution. Manifests mark completion, and hash checks detect persistent changes to protected inputs and software.

The physical selector supports parcels and independently weighted, dimensioned sub-parcel features without adding those features to the hydrologic parcel universe. The inventory contract carries feature identity and physical quantities; scientific evaluators assign environmental semantics. See [feature designs](standalone_generation.md#sub-parcel-implementation-features).

## Extending the framework

For an independent scientific model, implement a factory returning a callable
with required `metric_specs` as documented in [model integration](model_integration.md).
Declare its scientific data and additional source assets. Keep model-specific
logic, spatial translation, units and scientific validation within that
implementation. An external program can be invoked inside the evaluator
without changing the generic runner. Use stable IDs and explicit sampling
scopes for controlled experiments. Choose an existing physical design family
for a custom practice code; arbitrary design plugins are not yet exposed by the
strategy schema.

Alternative model formulations require separate scientific evaluations or separate studies; a single study does not automatically enumerate formulations. Reusing the same inventories controls physical implementation, while compatible metrics and matched forcing require scientific design.

## Annual execution during migration

The target architecture removes BMI mechanics. The shared evaluator contract
and resource lifecycle are established, reporting is nested under analysis,
and software checks use the verification package. The existing annual
BMI route is still present; a subsequent change will replace its meaningful
native sequencing with direct calls and retire the separate backend-selection
API and transport-specific verification evidence. New integrations use the
whole-inventory evaluator contract rather than that older path.

The bundled annual formulations and external annual BMI adapters retain a sequential response/cost transaction. They use shared physical placement and design algorithms but have different state, startup inputs, RNG policy and output schemas. Their `config`, `science`, `interfaces.bmi`, `analysis.reporting`, `outputs` and `verification` components are documented in the [coupled architecture reference](bundled_models/framework_architecture.md). Software verification and empirical scientific validation require distinct evidence. The current acceptance and portability reports retain their annual BMI scope while using the version-4 verification schema.

`implementation.coupled_generator` and `implementation.coupled_context` make coupled sampling and state ownership explicit. `implementation.coupled_replay` defines the saved records of a coupled run, `CoupledReplayRecord` and `CoupledPlacementRecord`. Coupled execution selects and evaluates implementations together; replay reproduces that run using recorded choices and placement-specific response draws with the original scientific inputs and seeds. These records do not contain a complete scientific-state snapshot and are distinct from the physical inventory contract. See [the replay explanation](terminology.md#what-is-a-coupled-replay-record).

The optional [fixed-inventory water-quality adapter](bundled_models/independent_inventory.md) invokes the same scientific kernels without the coupled driver or placement/cost draws. It prepares scientific tables, while coupled execution additionally reads strategy selection and cost inputs. The shared prepared payload uses empty selection arrays in fixed-inventory mode. The independent annual evaluator uses named scientific streams for controlled comparisons, while coupled execution preserves its established sequential RNG policy. An annual coupled replay cannot be substituted for a physical inventory, and coupled-specific diagnostics are not inputs to the generic inventory analyzer.
