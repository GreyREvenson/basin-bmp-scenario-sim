# Basin BMP Scenario Simulation Framework

A model-agnostic framework for stochastic generation, scientific evaluation and uncertainty analysis of spatially explicit best management practice (BMP) implementation scenarios.

## Generate, evaluate, inform

Environmental management decisions are affected by uncertainty in which practices will be adopted, where they will be installed, their physical characteristics, their costs and their environmental performance. This framework represents individual BMP implementations across a landscape, generates ensembles of plausible inventories under user-defined implementation strategies, and evaluates their consequences with compatible scientific models.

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
- **Inform:** summarize distributions of environmental outcomes, assess target attainment, and investigate variation in implementation, scientific parameters and conditional performance.

Possible applications include water quality, recharge, flooding, carbon storage and habitat. The framework provides the experimental machinery; the selected scientific model must provide the appropriate environmental calculations. These applications are not claims of bundled scientific capabilities.

## Scientific uncertainty

Uncertainty in implementation, design, costs, environmental conditions and BMP performance can reflect **aleatory variability**, **epistemic lack of knowledge**, or both. Structural uncertainty arises from the choice of model representation and is generally epistemic. Monte Carlo sampling error is a separate issue. Users need not vary every uncertain quantity: fixed inventories, deterministic evaluation, repeated scientific evaluation and crossed parameter-set/inventory experiments support controlled comparisons.

Read [concepts and experimental design](docs/concepts.md) and [uncertainty representation](docs/uncertainty_experiments.md) for definitions, sampling scopes and interpretation of variance components. Probability estimates are conditional on the specified strategy, scientific model and assumptions, not unconditional predictions of success.

## Quick start

Requires Python 3.10 or newer. From the repository root, install the core framework (NumPy, pandas and PyYAML):

```bash
python -m pip install -e .
```

Run the included small, synthetic [independent workflow tutorial](examples/independent/readme.md):

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/inventories
basin-bmp-evaluate examples/independent/evaluation.yaml outputs/inventories outputs/evaluation
basin-bmp-evaluate examples/independent/experiment.yaml outputs/inventories outputs/experiment
```

The generator exports a JSON file per physical inventory. The evaluator reads the same inventories for each experiment and produces individual responses, a summary and a run manifest. Use new or empty output directories and check the manifest for `complete`. The included evaluator demonstrates a simple treated-area/recharge proxy, **not a calibrated hydrologic model**.

To connect your own model, supply a Python factory returning a callable `evaluate(inventory, rng)`. A deterministic evaluator may ignore the RNG. A stochastic evaluator can sample uncertain parameters or environmental conditions, run an external executable, and report the required numerical responses. See the [model integration guide](docs/inventory_evaluation.md).

## Documentation

| Topic | Guide |
|---|---|
| Scientific concepts, workflows and scope | [Concepts](docs/concepts.md) |
| Generate inventories, strategy schema and cost assumptions | [BMP scenario generation](docs/standalone_generation.md) |
| Connect scientific models, metrics and paired baselines | [Independent evaluation](docs/inventory_evaluation.md) |
| Aleatory, epistemic and structural uncertainty | [Controlled uncertainty experiments](docs/uncertainty_experiments.md) |
| Analyze outcomes and compare strategies | [Ensemble interpretation](docs/ensemble_analysis.md) |
| Reproducibility, manifests and verification | [Run integrity](docs/run_integrity.md), [developer verification](docs/release_verification.md) |
| Software responsibilities and extension points | [Framework architecture](docs/framework_architecture.md) |
| Optional bundled annual scientific models | [Scientific model reference](docs/bundled_models/index.md) |

See the [complete documentation index](docs/index.md).

## Coupled scientific evaluation (optional)

Some strategies require scientific feedback before selecting the next BMP. The framework also provides an annual, sequential BMI coupling path with bundled statistical and PLET/RUSLE pollutant models and an external annual backend interface. Install the optional dependencies with `python -m pip install -e ".[native]"`. These models illustrate a different execution approach; they do not define the core framework, and they do not yet directly evaluate standalone inventories. See [bundled scientific implementations](docs/bundled_models/index.md) for scientific assumptions, configurations and examples.

## Scope and reproducibility

The core uses parcel identifiers, physical dimensions and treatment fractions; it does not infer exact construction footprints or engineering suitability. The independent evaluation contract exchanges scalar responses, not full rasters or time series. The current generator and independent evaluator run serially. The scientific model developer is responsible for physical validity, correlations, model state and consistent paired forcing. Technical verification does not establish empirical validity.

Archive the strategy, source landscape and ID mapping, evaluator and its data, seeds, environment, manifests and results. Cite the repository and exact version or Git commit when using the framework in scientific work. See [contributing](contributing.md) and [license](license.md).
