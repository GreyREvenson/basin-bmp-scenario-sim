# Framework architecture

[Documentation index](index.md)

Developed for water-quality management, the framework isolates the scientific definition of environmental responses from physical implementation. The core experimental object is a validated physical inventory (`domain/inventory.py`). The producer does not import scientific models; independent evaluators consume inventory records without owning placement decisions. Both use the same schema. Models define their own response metrics and scientific calculations.

```mermaid
flowchart LR
    S[Strategy YAML or Python mapping] --> G[StandaloneStrategy]
    GIS[GeoPackage parcel source] --> P[Resolve physical domain]
    P --> G
    G --> I[Physical inventory contract]
    I --> E[Independent evaluation runner]
    F[Evaluator factory and declared assets] --> E
    U[Parameter sets and scientific repetitions] --> E
    E --> R[Validated scalar responses]
    R --> A[Summaries, targets and contrasts]
    I --> C[Completed-run decision analysis]
    R --> C
```

## Responsibilities and canonical modules

| Module (under `basin_bmp_sim`) | Responsibility |
|---|---|
| `scenarios.standalone` | Prepare strategy, create fresh realization state, generate physical inventory |
| `scenarios.parcel_source` | Resolve explicit GeoPackage attributes and optional projected geometry into the same inline strategy |
| `scenarios` and `bmp` | Shared placement eligibility, selection, physical design and practice metadata; coupled-only sampling/response modules also live here |
| `domain.inventory` | Validate the model-independent physical exchange record |
| `domain.statistics_validation`, `common` | Numeric validation, distributions, shared I/O and path safety |
| `interfaces.inventory_evaluation` | Metric declarations, response validation and individual evaluation |
| `interfaces.uncertainty` | Experiment definitions, outer draws and keyed RNG helpers |
| `execution.generate_inventory`, `execution.evaluate_inventory` | File orchestration, seeds, manifest lifecycle and content verification |
| `analysis.inventory_summary`, `analysis.uncertainty_experiment` | Generic response summaries, finite-grid variance partition, targets, matched comparisons |
| `execution.inventory_artifacts`, `execution.analyze_inventory` | Verified completed-run ingestion and model-independent strategy reports |
| `analysis.inventory_decisions`, `analysis.pareto` | Physical occurrence frequencies, joint attainment, cost effectiveness and non-dominance |
| `execution.input_provenance` | Framework, software and declared asset fingerprints |

`reference_backend.inventory_demo` demonstrates the evaluator factory contract without framework imports. It is an illustrative calculation, not scientific validation. Core installation requires NumPy, pandas and PyYAML. The independent execution path does not import native science, native configuration or BMI components unless the selected evaluator needs them. `interfaces.annual_inventory_evaluator` is an optional bridge to the bundled annual water-quality science; it imports native input loaders and scientific kernels only when selected.

## State ownership and reproducibility

A standalone strategy owns prepared physical inputs; each generation call creates fresh stochastic state. Physical placement/design and cost streams are separate. Independent evaluation has its own seed domain, derived from the evaluation base seed and inventory ID; an experiment derives additional keys for outer parameter sets and repetitions. The factory is instantiated once per parameter set (once per ordinary run). It must reset mutable scientific state for each evaluation. A fresh inventory copy is supplied to the callable, and model responses are validated before writing.

The core generator and evaluator currently run serially. The evaluator retains scalar responses for summary quantiles. Output directories are isolated, manifests mark completion, and hash checks detect persistent input changes. See [run integrity](run_integrity.md).

## Extending the framework

For an independent scientific model, implement a factory returning a callable as documented in [independent evaluation](inventory_evaluation.md). Declare the model's scientific data and additional source assets. Keep model-specific logic, units and scientific validation within the model. Use stable IDs and explicit sampling scopes for controlled experiments. Choose an existing physical design family for a custom practice code; arbitrary design plugins are not yet exposed by the strategy schema.

## Optional coupled architecture

The bundled annual models and external annual BMI adapters retain a sequential response/cost transaction. They use shared placement and design algorithms but have different state, startup inputs, RNG policy, and output schemas. Their `config`, `science`, `interfaces.bmi`, `results`, and `certification` components are documented in the [coupled architecture reference](bundled_models/framework_architecture.md). The optional [fixed-inventory water-quality adapter](bundled_models/independent_inventory.md) invokes the same scientific kernels without the coupled driver or placement/cost draws. The fixed-inventory adapter prepares only scientific tables; coupled execution additionally reads strategy selection and cost inputs. The shared prepared payload uses empty selection arrays in fixed-inventory mode rather than constructing artificial placement probabilities. The annual replay format is not the physical inventory schema. Do not assume that a standalone inventory can be supplied to a coupled annual backend or that its model-specific diagnostics can be read by the generic analysis code.

The standalone selector also supports independently weighted, dimensioned sub-parcel features without adding those sites to the hydrologic parcel universe. The shared inventory contract carries the feature ID and physical quantities; scientific evaluators assign environmental semantics. The optional annual evaluator uses named scientific streams for controlled comparisons, while coupled execution preserves its established sequential RNG policy. See the [feature design guide](standalone_generation.md#sub-parcel-implementation-features) and [annual scientific evaluator](bundled_models/independent_inventory.md).

The [streaming runner](streaming_execution.md) reuses the physical generator and scientific evaluation contract. Worker processes own model state; the parent reduces results in stable order and commits online statistics and optional records together.
