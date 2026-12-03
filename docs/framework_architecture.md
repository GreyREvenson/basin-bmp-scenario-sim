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
| `interfaces.inventory_evaluation`, `interfaces.uncertainty` | Metric declarations, response validation, experiment definitions, outer draws and keyed RNG helpers. |
| `execution.study` | Expand study strategies, coordinate execution, verify study manifests, and invoke analysis and reporting. |
| `execution.generate_inventory`, `evaluate_inventory`, `stream_inventory` | File orchestration, seed policies, run lifecycle, content verification and optional streaming checkpoints. |
| `execution.inventory_artifacts`, `execution.analyze_inventory` | Verified completed-run ingestion and model-independent strategy reports. |
| `analysis` | Response summaries, descriptive uncertainty partitions, physical occurrence frequencies, joint attainment, cost effectiveness and non-dominance. |
| `reporting.inventory_figures`, `comparison_figures`, `uncertainty_figures`, `annual_figures` | Render completed independent, coupled-comparison, uncertainty and native annual outputs. Study and inventory-plot CLI handling remains in the execution layer. |
| `execution.input_provenance` | Scientific asset discovery for the bundled adapter and framework, software and input fingerprints. |
| `science.formulations` | Approved model-formulation registry, method-plan construction and bundled annual scientific assembly. |

`reference_backend.inventory_demo` demonstrates the evaluator factory contract without framework imports. It is an illustrative calculation, not scientific validation. Core installation requires NumPy, pandas and PyYAML. The independent execution path does not import native science, native configuration or BMI components unless the selected evaluator needs them. `interfaces.annual_inventory_evaluator` is an optional bridge to the bundled annual water-quality formulations; it imports native input loaders and scientific kernels only when selected. Figure dependencies are optional for the independent workflow.

## Configuration and provenance

A study separates alternatives and execution settings from the scientific evaluation definition. It accepts reusable strategy YAML files or expands inline strategies using `strategy_defaults`. Inline defaults are shallow replacements, and expanded strategy files are retained under `strategy_configs/`. The physical resolver reads the landscape and optional `cost_table`; it does not sample scientific responses.

The bundled annual evaluator's `input_files.model_config` points to a formulation YAML. File runners discover that formulation's scientific dependencies and fingerprint them together with declared assets. External evaluators declare their files and directories explicitly. Path and content checks protect scientific inputs and output directories; provenance also includes installed framework source and runtime versions. See [study configuration](study_execution.md#configuration-roles-and-terminology) and [run integrity](run_integrity.md).

## State ownership and reproducibility

An implementation strategy owns prepared physical inputs; each generation call creates fresh stochastic state. Physical placement/design and cost streams are separate. Independent evaluation has its own seed domain, derived from the evaluation base seed and inventory ID; a controlled experiment derives additional keys for outer parameter sets and repetitions. The factory is instantiated once per parameter set in the serial evaluator and once per parameter set within each streaming worker process. It must reset mutable scientific state for each evaluation. A fresh inventory copy is supplied to the callable, and model responses are validated before publication.

The standalone generation and decoupled evaluation runners are serial. The [streaming runner](streaming_execution.md) supports independent worker processes; the parent reduces results in stable order and commits statistics and optional records together. Streaming retention controls whether full records, scalar responses or only accumulated summaries are retained. Summary-only output cannot answer questions that require observations or statistics not retained during execution. Manifests mark completion, and hash checks detect persistent changes to protected inputs and software.

The physical selector supports parcels and independently weighted, dimensioned sub-parcel features without adding those features to the hydrologic parcel universe. The inventory contract carries feature identity and physical quantities; scientific evaluators assign environmental semantics. See [feature designs](standalone_generation.md#sub-parcel-implementation-features).

## Extending the framework

For an independent scientific model, implement a factory returning a callable as documented in [independent evaluation](inventory_evaluation.md). Declare its scientific data and additional source assets. Keep model-specific logic, units and scientific validation within that implementation. Use stable IDs and explicit sampling scopes for controlled experiments. Choose an existing physical design family for a custom practice code; arbitrary design plugins are not yet exposed by the strategy schema.

Alternative model formulations require separate scientific evaluations or separate studies; a single study does not automatically enumerate formulations. Reusing the same inventories controls physical implementation, while compatible metrics and matched forcing require scientific design.

## Optional coupled architecture

The bundled annual formulations and external annual BMI adapters retain a sequential response/cost transaction. They use shared physical placement and design algorithms but have different state, startup inputs, RNG policy and output schemas. Their `config`, `science`, `interfaces.bmi`, `reporting` and `certification` components are documented in the [coupled architecture reference](bundled_models/framework_architecture.md). The `certification` package checks software contracts and evidence; it does not establish empirical scientific validity.

`implementation.coupled_generator` and `implementation.coupled_context` make coupled sampling and state ownership explicit. `implementation.coupled_replay` defines the saved records of a coupled run, `CoupledReplayRecord` and `CoupledPlacementRecord`. Coupled execution selects and evaluates implementations together; replay reproduces that run using recorded choices and placement-specific response draws with the original scientific inputs and seeds. These records do not contain a complete scientific-state snapshot and are distinct from the physical inventory contract. See [the replay explanation](terminology.md#what-is-a-coupled-replay-record).

The optional [fixed-inventory water-quality adapter](bundled_models/independent_inventory.md) invokes the same scientific kernels without the coupled driver or placement/cost draws. It prepares scientific tables, while coupled execution additionally reads strategy selection and cost inputs. The shared prepared payload uses empty selection arrays in fixed-inventory mode. The independent annual evaluator uses named scientific streams for controlled comparisons, while coupled execution preserves its established sequential RNG policy. An annual coupled replay cannot be substituted for a physical inventory, and coupled-specific diagnostics are not inputs to the generic inventory analyzer.
