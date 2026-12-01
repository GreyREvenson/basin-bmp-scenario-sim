# Basin BMP Scenario Simulation Framework

A model-agnostic framework for stochastic generation, scientific evaluation and uncertainty analysis of spatially explicit best management practice (BMP) implementation scenarios, developed primarily for watershed water-quality management.

## Generate, evaluate, inform

The framework was developed to support watershed water-quality planning: where and which BMPs might be implemented, how much implementation might cost, how pollutant loads (such as nitrogen, phosphorus and sediment) might respond, and how likely a strategy is to achieve water-quality objectives. It represents individual BMP implementations across a landscape and generates ensembles of plausible inventories under user-defined implementation strategies. Scientific models evaluate the environmental consequences of those inventories.

The **physical BMP inventory**, rather than a particular environmental model, is the common experimental input. An inventory identifies each implementation, its host spatial unit, physical design, treated units and optional cost. Use the inventory directly for implementation studies or evaluate the same inventory with alternative models.

```mermaid
flowchart TD
    S[Landscape and implementation strategy] --> G[Stochastic physical BMP generation]
    G --> I[Ensemble of individual BMP inventories]
    I --> D[Deterministic model]
    I --> P[Deterministic model with sampled inputs or parameters]
    I --> M[Stochastic model]
    D --> A[Environmental metrics and ensemble analysis]
    P --> A
    M --> A
    I --> B[Implementation and cost analysis]
```

- **Generate:** sample eligible locations, practice types, designs and optional costs, subject to implementation constraints. No environmental model is required.
- **Evaluate:** supply a scientific evaluator that consumes an inventory and returns named environmental metrics with declared units and spatial and temporal supports. The same inventories can be reused across model structures or parameterizations.
- **Inform:** summarize distributions of environmental outcomes, assess joint budget and environmental target attainment, compare strategy trade-offs and investigate variation in implementation, scientific parameters and conditional performance.

Water quality is the original and primary application, but the experimental machinery is not specific to pollutants or a particular watershed model. Problems involving spatially distributed management interventions can use the same approach to evaluate groundwater recharge, flood mitigation, carbon storage, habitat or other environmental outcomes. The selected scientific model must provide the appropriate calculations; these additional applications are not claims of bundled scientific capabilities.

## Scientific uncertainty

Uncertainty in implementation, design, costs, environmental conditions and BMP performance can reflect **aleatory variability**, **epistemic lack of knowledge**, or both. Structural uncertainty arises from the choice of model representation and is generally epistemic. Monte Carlo sampling error is a separate issue. Users need not vary every uncertain quantity: fixed inventories, deterministic evaluation, repeated scientific evaluation and crossed parameter-set/inventory experiments support controlled comparisons.

Read [concepts and experimental design](docs/concepts.md) and [uncertainty representation](docs/uncertainty_experiments.md) for definitions, sampling scopes and interpretation of variance components. Probability estimates are conditional on the specified strategy, scientific model and assumptions, not unconditional predictions of success.

## Quick start

Requires Python 3.10 or newer. From the repository root, install the core framework (NumPy, pandas and PyYAML):

```bash
python -m pip install -e .
```

For water-quality studies, see [independent evaluation with the bundled annual pollutant models](docs/bundled_models/independent_inventory.md) and the [East Fork watershed examples](examples/east_fork/readme.md). The bundled models require the optional `native` installation extra. You can also integrate your own water-quality model without using the bundled formulations.

To learn the core workflow without native dependencies, run the included small, synthetic [independent workflow tutorial](examples/independent/readme.md):

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/inventories
basin-bmp-evaluate examples/independent/evaluation.yaml outputs/inventories outputs/evaluation
basin-bmp-evaluate examples/independent/experiment.yaml outputs/inventories outputs/experiment
basin-bmp-analyze examples/independent/analysis.yaml outputs/decision_report.json
```

For real landscapes, read parcel dimensions, eligibility, weights and drainage directly from a GeoPackage and optionally export normalized GIS join tables. See the [GIS workflow](docs/gis_workflow.md) and runnable East Fork example.

In the decoupled workflow, the generator exports a JSON file per physical inventory. The evaluator reads the same inventories for each experiment and produces individual responses, a summary and a run manifest. Use new or empty output directories and check the manifest for `complete`. The tutorial intentionally demonstrates generalizability beyond water quality with a simple treated-area/recharge proxy, **not a calibrated hydrologic model**.

For large uncertainty experiments, the [streaming workflow](docs/streaming_execution.md) generates and evaluates inventories in bounded batches, updates ensemble statistics and decision targets, and optionally retains only selected results. It supports parallel evaluation and checkpoint recovery.

To connect your own model, supply a Python factory returning a callable `evaluate(inventory, rng)`. A deterministic evaluator may ignore the RNG. A stochastic evaluator can sample uncertain parameters or environmental conditions, run an external executable, and report the required numerical responses. See the [model integration guide](docs/inventory_evaluation.md).

## Documentation

| Topic | Guide |
|---|---|
| Scientific concepts, workflows and scope | [Concepts](docs/concepts.md) |
| Generate inventories, strategy schema and cost assumptions | [BMP scenario generation](docs/standalone_generation.md) |
| Connect scientific models, metrics and paired baselines | [Independent evaluation](docs/inventory_evaluation.md) |
| Aleatory, epistemic and structural uncertainty | [Controlled uncertainty experiments](docs/uncertainty_experiments.md) |
| Large ensembles and output retention | [Streaming execution](docs/streaming_execution.md) |
| Analyze outcomes and compare strategies | [Ensemble interpretation](docs/ensemble_analysis.md) |
| Reproducibility, manifests and verification | [Run integrity](docs/run_integrity.md), [developer verification](docs/release_verification.md) |
| Software responsibilities and extension points | [Framework architecture](docs/framework_architecture.md) |
| Water-quality evaluation with bundled annual models | [Scientific model reference](docs/bundled_models/index.md), [fixed-inventory evaluation](docs/bundled_models/independent_inventory.md) |

See the [complete documentation index](docs/index.md).

## Coupled scientific evaluation (optional)

Some strategies require scientific feedback before selecting the next BMP. The framework also provides an annual, sequential BMI coupling path with bundled statistical and PLET/RUSLE pollutant models and an external annual backend interface. Install the optional dependencies with `python -m pip install -e ".[native]"`. The bundled annual models also evaluate fixed standalone inventories through an optional [water-quality evaluator](docs/bundled_models/independent_inventory.md) (including compatible animal feeding operation configurations). The coupled path remains appropriate for feedback-dependent implementation; neither path defines the core framework. See [bundled scientific implementations](docs/bundled_models/index.md) for scientific assumptions, configurations and examples.

## Scope and reproducibility

The core uses parcel identifiers, physical dimensions and treatment fractions; it does not infer exact construction footprints or engineering suitability. The independent evaluation contract exchanges scalar responses, not full rasters or time series. The decoupled generator and evaluator run serially; the streaming runner supports independent process workers. The scientific model developer is responsible for physical validity, correlations, model state and consistent paired forcing. Technical verification does not establish empirical validity.

Archive the strategy, source landscape and ID mapping, evaluator and its data, seeds, environment, manifests and results. Cite the repository and exact version or Git commit when using the framework in scientific work. See [contributing](contributing.md) and [license](license.md).
