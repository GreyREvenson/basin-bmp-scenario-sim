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

- **Generate physical inventories.** Sample eligible locations, practice types, designs and optional costs under the implementation constraints.
- **Evaluate each inventory.** A scientific evaluator returns named environmental metrics with declared units and spatial and temporal supports.
- **Compare strategies.** Summarize environmental outcomes, estimate joint budget and target attainment, and investigate variation in implementation, scientific parameters and conditional performance.

One study coordinates all configured strategies under one shared evaluation definition. To compare model formulations on identical implementations, retain the physical inventories and evaluate them separately with each formulation. See the [terminology reference](docs/terminology.md) and [study configuration guide](docs/study_execution.md).

Water quality is the original and primary application, but the experimental machinery is not specific to pollutants or a particular environmental model. Problems involving spatially distributed management interventions may be able to use the same approach to evaluate groundwater recharge, flood mitigation, carbon storage, habitat or other environmental outcomes. The selected scientific model must provide the appropriate calculations; these additional applications are not claims of bundled scientific capabilities.

## Scientific uncertainty

Uncertainty in BMP impacts may reflect **aleatory variability** and/or **epistemic lack of knowledge**. Implementation, design, costs, environmental conditions and BMP performance can involve either or both; uncertainty in model structure is generally epistemic. The framework can propagate these uncertainties when they are represented by the chosen inputs and experimental design. Their classification depends on the study question and available evidence, and is not inferred automatically from a parameter name or probability distribution. Monte Carlo sampling error from a finite ensemble is a separate issue.

Read [concepts and experimental design](docs/concepts.md) and [uncertainty representation](docs/uncertainty_experiments.md) for definitions, sampling scopes and interpretation of variance components. Probability estimates are conditional on the specified strategy, scientific model formulation and assumptions, not unconditional predictions of success.

## Quick start

Use Python 3.10 or newer and run the commands from the repository root. Start with the small East Fork water-quality study. It evaluates three physical inventories per strategy with fixed scientific inputs. The two strategies cap cover-crop placement at 20 and 10, respectively.

```bash
python -m pip install -e ".[native]"
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke_study
basin-bmp-report outputs/east_fork_smoke_study
```

The run command executes every strategy in the study. The report command reads the completed study and produces a strategy comparison and figures. Under `outputs/east_fork_smoke_study/`, open `report/decision_report.json` for numerical results and `report/figures/plot_index.json` to find the figures. Six evaluations are enough to check that the workflow runs. They give little information about the tails of an outcome distribution.

### Run a larger water-quality study

The stochastic East Fork example evaluates three strategies, each with 100 physical inventories, five scientific parameter sets and two conditional replicates (3,000 evaluations). Use a fresh output directory for each new run.

```bash
basin-bmp-run examples/east_fork/statistical/stochastic/study.yaml outputs/east_fork_study
basin-bmp-report outputs/east_fork_study
```

The study compares percentile envelopes and the probability of reaching illustrative load-reduction targets within a budget. Those probabilities depend on the supplied landscape, strategy constraints, costs, scientific assumptions and thresholds. The [East Fork guide](examples/east_fork/readme.md) explains how to run a smaller preview, scale up a copy and read each figure.

### Try the model-independent workflow

This synthetic two-parcel example crosses 12 physical inventories with three parameter sets and four replicates. Its evaluator returns a treated-area recharge proxy. Install the reporting extra to run the example and render its figures.

```bash
python -m pip install -e ".[reporting]"
basin-bmp-run examples/independent/study.yaml outputs/independent_study
basin-bmp-report outputs/independent_study
```

To adapt a study, use `study.yaml` to name the strategies and choose the execution mode, define placement rules and costs in the strategy inputs, and select the evaluator, metrics and scientific experiment in the evaluation file. The East Fork evaluator also reads a local `formulation.yaml`. For paired comparisons across formulations, a decoupled study saves each physical inventory for reuse. Streaming studies can instead retain ensemble summaries, selected responses or detailed records. See the [independent tutorial](examples/independent/readme.md), [study configuration guide](docs/study_execution.md) and [GIS workflow](docs/gis_workflow.md).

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

Scientific integrations supply a Python factory that prepares an evaluator with a `metric_specs` declaration and an `evaluate(inventory, rng)` callable. A deterministic calculation can ignore the RNG. For a bundled annual formulation, the [fixed-inventory evaluation guide](docs/bundled_models/independent_inventory.md) describes the water-quality evaluator and supported animal feeding operation inputs. The [model integration guide](docs/model_integration.md) explains how to connect another model.

## Scope and reproducibility

The core uses parcel identifiers, physical dimensions and treatment fractions; it does not infer exact construction footprints or engineering suitability. The independent evaluation contract exchanges scalar responses, not full rasters or time series. The decoupled generator and evaluator run serially; the streaming runner supports independent process workers. The scientific model developer is responsible for physical validity, correlations, model state and consistent paired forcing. Technical verification does not establish empirical validity.

Archive the strategy, source landscape and ID mapping, evaluator and its data, seeds, environment, manifests and results. Cite the repository and exact version or Git commit when using the framework in scientific work. See [contributing](contributing.md) and [license](license.md).
