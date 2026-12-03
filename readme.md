# Basin BMP Simulation Framework

A model-agnostic framework for uncertainty analysis and probabilistic assessment of watershed best management practice (BMP) implementation strategies.

## Scientific motivation

Watershed water-quality planning is inherently uncertain. The locations, types, designs, costs and extent of future BMP implementation are rarely known with certainty. The environmental benefits of individual practices also vary across landscapes and environmental conditions, and predictions of their collective watershed-scale effects are subject to substantial scientific uncertainty. A single prescribed implementation scenario and a single prediction of its effects can therefore provide an incomplete basis for management decisions.

The framework was developed to help watershed managers, researchers and other stakeholders explicitly account for these uncertainties and assess **the likelihood of achieving water-quality targets** under alternative BMP implementation strategies. By evaluating ensembles of plausible, spatially explicit implementations, users can examine distributions of predicted pollutant loads and costs, the probability of meeting environmental objectives within available resources, and the robustness of decisions to uncertain implementation and scientific assumptions. The framework supports investigation of uncertainty sources as well as propagation of uncertainty into predicted outcomes.

## Workflow description

The user describes the study domain and one or more BMP implementation strategies, such as implementing cover crops and treatment wetlands within specified financial constraints. A stochastic BMP inventory generator creates an ensemble of individual BMP inventories for the study domain. Individual BMP and inventory-wide costs are optionally estimated using a simple cost model with fixed or stochastic rates supplied by the user. Scientific evaluators then apply selected environmental **model formulations** and **parameterizations** to predict aggregate impacts and, where supported, individual attributable impacts.

The framework is intended to be model agnostic and facilitate evaluation of the same physical inventories across alternative model formulations, parameterizations and environmental conditions. The **physical BMP inventory** is the common experimental input. An inventory identifies each implementation, its host spatial unit, physical design, treated units and optional cost. Inventories can also be generated and analyzed for implementation and cost questions without an environmental evaluator.

```mermaid
flowchart TD
    S["Landscape and implementation strategy"] --> G["Stochastic inventory generation and optional costs"]
    G --> I["Physical inventory ensemble"]
    I --> E["Scientific evaluation"]
    I --> A["Ensemble and decision analysis"]
    E --> A
```

- **Generate:** sample eligible locations, practice types, designs and optional costs, subject to implementation constraints. No environmental model is required.
- **Evaluate:** supply a scientific evaluator that consumes an inventory and returns named environmental metrics with declared units and spatial and temporal supports. 
- **Inform:** summarize distributions of environmental outcomes, assess joint budget and environmental target attainment, compare strategy trade-offs and investigate variation in implementation, scientific parameters and conditional performance.

One study coordinates all configured strategies under one shared evaluation definition. To compare alternative model formulations, evaluate retained inventories in separate scientific runs or configure separate studies; the study command does not automatically cross a list of formulations. See the [terminology reference](docs/terminology.md) and [study configuration guide](docs/study_execution.md).

Water quality is the original and primary application, but the experimental machinery is not specific to pollutants or a particular environmental model. Problems involving spatially distributed management interventions may be able to use the same approach to evaluate groundwater recharge, flood mitigation, carbon storage, habitat or other environmental outcomes. The selected scientific model must provide the appropriate calculations; these additional applications are not claims of bundled scientific capabilities.

## Scientific uncertainty

Uncertainty in BMP impacts may reflect **aleatory variability** and/or **epistemic lack of knowledge**. Implementation, design, costs, environmental conditions and BMP performance can involve either or both; uncertainty in model structure is generally epistemic. The framework can propagate these uncertainties when they are represented by the chosen inputs and experimental design. Their classification depends on the study question and available evidence, and is not inferred automatically from a parameter name or probability distribution. Monte Carlo sampling error from a finite ensemble is a separate issue.

Read [concepts and experimental design](docs/concepts.md) and [uncertainty representation](docs/uncertainty_experiments.md) for definitions, sampling scopes and interpretation of variance components. Probability estimates are conditional on the specified strategy, scientific model formulation and assumptions, not unconditional predictions of success.

## Quick start

Requires Python 3.10 or newer. From the repository root, install the core framework (NumPy, pandas and PyYAML):

```bash
python -m pip install -e .
```

For the primary water-quality use case, install the optional native dependencies and follow the [stochastic East Fork planning demonstration](examples/east_fork/readme.md#stochastic-water-quality-planning-demonstration). It compares three implementation strategies with stochastic pollutant generation, BMP performance, costs and uncertain failure probabilities. It produces percentile envelopes and probability-of-attainment curves and heatmaps. The distributed scientific inputs and decision thresholds are illustrative, not a calibrated assessment or recommended regulatory targets.

The full demonstration executes 3,000 scientific evaluations. Use the [small software smoke test](examples/east_fork/readme.md#uncertainty-informed-water-quality-planning-tutorial) if you only want to check installation and the end-to-end workflow. Its six evaluations across two strategies are deliberately not a scientific uncertainty demonstration.

```bash
python -m pip install -e ".[native]"
basin-bmp-run examples/east_fork/statistical/stochastic/study.yaml outputs/east_fork_study
basin-bmp-report outputs/east_fork_study
```

In each self-contained parameterization directory, `study.yaml` defines management alternatives, `evaluation.yaml` defines the scientific experiment, and `formulation.yaml` configures the selected model formulation. Costs come from the local `bmp_cost.csv`; the full example defines alternatives inline rather than repeating the common strategy inputs. The first command executes all three configured strategies. The second analyzes the verified completed runs and generates all applicable figures under `outputs/east_fork_study/report/`. The [study execution guide](docs/study_execution.md) explains both streaming and decoupled modes, retention, resume and reporting. The [East Fork guide](examples/east_fork/readme.md) explains how to reduce the example's size or use the small six-evaluation, two-strategy smoke study. See the [annual model integration reference](docs/bundled_models/independent_inventory.md) for the optional bundled formulations, or integrate your own water-quality model.

To learn the core workflow without native dependencies, run the included small, synthetic [independent workflow tutorial](examples/independent/readme.md):

```bash
python -m pip install -e ".[reporting]"
basin-bmp-run examples/independent/study.yaml outputs/independent_study
basin-bmp-report outputs/independent_study
```

For specialized experiments, see [decomposing the study commands](docs/advanced_commands.md). The four East Fork formulation/parameterization directories include illustrative animal feeding operation inputs.

For real landscapes, read parcel dimensions, eligibility, weights and drainage directly from a GeoPackage and optionally export normalized GIS join tables. See the [GIS workflow](docs/gis_workflow.md) and runnable East Fork example.

In the decoupled workflow, the generator exports a JSON file per physical inventory. The evaluator reads the same inventories for each experiment and produces individual responses, a summary and a run manifest. Use new or empty output directories and check the manifest for `complete`. The tutorial intentionally demonstrates generalizability beyond water quality with a simple treated-area/recharge proxy, **not a calibrated hydrologic model**.

For large uncertainty experiments, the [streaming workflow](docs/streaming_execution.md) generates and evaluates inventories in bounded batches, updates ensemble statistics and decision targets, and optionally retains only selected results. It supports parallel evaluation and checkpoint recovery.

To connect your own model, supply a Python factory returning a callable `evaluate(inventory, rng)` with a required `metric_specs` declaration. A deterministic evaluator may ignore the RNG. An evaluator can run Python calculations or an external program and return the declared numerical responses. The framework owns its prepared lifetime and calls an optional `close()` method for resource cleanup. See the [model integration guide](docs/model_integration.md) and [evaluation configuration reference](docs/inventory_evaluation.md).

## Documentation

| Topic | Guide |
|---|---|
| Scientific concepts, workflows and scope | [Concepts](docs/concepts.md) |
| Terms, configuration roles and source organization | [Terminology reference](docs/terminology.md) |
| Generate inventories, strategy schema and cost assumptions | [BMP inventory generation](docs/standalone_generation.md) |
| Connect a model formulation and manage execution resources | [Model integration](docs/model_integration.md) |
| Configure metrics, paired baselines and evaluation outputs | [Independent evaluation](docs/inventory_evaluation.md) |
| Aleatory, epistemic and structural uncertainty | [Controlled uncertainty experiments](docs/uncertainty_experiments.md) |
| Run and report a complete multi-strategy study | [Study execution](docs/study_execution.md) |
| Run individual execution and reporting stages | [Advanced commands](docs/advanced_commands.md) |
| Large ensembles and output retention | [Streaming execution](docs/streaming_execution.md) |
| Analyze outcomes and compare strategies | [Ensemble interpretation](docs/ensemble_analysis.md) |
| Reproducibility, manifests and verification | [Run integrity](docs/run_integrity.md), [developer verification](docs/release_verification.md) |
| Software responsibilities and extension points | [Framework architecture](docs/framework_architecture.md) |
| Water-quality evaluation with bundled annual models | [Scientific model reference](docs/bundled_models/index.md), [fixed-inventory evaluation](docs/bundled_models/independent_inventory.md) |

See the [complete documentation index](docs/index.md).

For developers, all figure renderers are under `analysis/reporting`, numerical
annual BMP summaries are under `analysis/annual`, persisted annual trajectory
I/O is under `outputs`, and software checks are under `verification`. The
[terminology and import guide](docs/terminology.md#python-import-changes-and-compatibility)
lists the renamed Python modules and commands. The two primary study commands
and completed scientific output formats remain unchanged.

## Annual execution during migration

The study workflow evaluates physical inventories through a model-neutral Python callable. The bundled native annual workflow also uses direct Python calls. New scientific integrations implement the [evaluator contract](docs/model_integration.md); they do not need a prescribed internal model lifecycle. The former BMI adapters and selected-backend API have been removed. See the [source and execution migration guide](docs/source_migration.md) for changed Python imports and historical result support, and [developer verification](docs/release_verification.md) for checks of the supported study workflow.

The bundled annual formulations evaluate fixed inventories through the optional [water-quality evaluator](docs/bundled_models/independent_inventory.md), including compatible animal feeding operation configurations. Install the native dependencies with `python -m pip install -e ".[native]"`. See [bundled scientific implementations](docs/bundled_models/index.md) for scientific assumptions, configurations and examples.

An `AnnualReplayRecord` saves the native annual run’s placement choices, designs, scientific response draws, recovery gains and costs. Replaying it requires the original scientific inputs and matching seeds. It is distinct from the physical inventory used to compare formulations. See [the replay explanation](docs/terminology.md#what-is-an-annual-replay-record).

## Scope and reproducibility

The core uses parcel identifiers, physical dimensions and treatment fractions; it does not infer exact construction footprints or engineering suitability. The independent evaluation contract exchanges scalar responses, not full rasters or time series. The decoupled generator and evaluator run serially; the streaming runner supports independent process workers. The scientific model developer is responsible for physical validity, correlations, model state and consistent paired forcing. Technical verification does not establish empirical validity.

Archive the strategy, source landscape and ID mapping, evaluator and its data, seeds, environment, manifests and results. Cite the repository and exact version or Git commit when using the framework in scientific work. See [contributing](contributing.md) and [license](license.md).
