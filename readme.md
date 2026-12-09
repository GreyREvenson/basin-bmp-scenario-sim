# Basin BMP Simulation Framework

`basin-bmp-sim` is a **model-agnostic framework for uncertainty analysis in watershed best management practice (BMP) planning**. It stochastically generates ensembles of spatially explicit BMP inventories and facilitates predictions of their environmental effects across ensembles of model structures, parameter sets, and stochastic response replicates. The software separates the description of the BMP inventories from the models that predict their effects, allowing saved BMP inventories to be evaluated across assumed model structures, parameterizations, and replicates. 

This framework is intended to help **incorporate important dimensions of uncertainty into the BMP planning problem, understand their consequences, and assess the liklihood of meeting pollution reduction targets**. It makes selected assumptions explicit, propagates them through scientific evaluations and supports comparison of the resulting outcomes. 

The framework is currently bundled with two model formulations that can evaluate invidiual BMP and inventory-wide impacts on annual water-mediated pollution from individual land-parcels and at watershed-outlets. The bundled formulations are demonstrative; the framework is intended to facilitate use of alternative model formulations and formulation-specific parameterizations.

The first bundled formulation uses empirically-based pollutant export coefficients, BMP efficiency coefficients, and parcel-to-outlet pollutant delivery coefficients; and is intended as a stochastic model for which the user describes (i.e., parameterizes) distributions of plausible model values (e.g., distributions of export coefficients) and uses the framework to drive the model to create and then analysize ensembles of model replicates (i.e., replicative executions of the stochastic model with otherwise constant model structure and assumptions).    

The second bundled formulation is a reduced form implementation the US EPA's Pollutant Load Estimation Tool (PLET), using a modified curve number method and RUSLE equations to predict BMP treatment and impacts for invidual land-parcels and in-aggregate at the watershed outlets. The second formulation is intented to demonstrate how the framework can drive a process based model using an ensemble of model-specific parameter sets depicting alternative system assumptions.        

## Uncertainty in watershed BMP planning

Watershed-scale BMP planning in inheretly uncertain. The type, location, and physical characteristics of BMPs that will eventually be added to the watershed are rarely known with certainty. Once installed, the BMPs may encounter different pollutant loads, operating conditions, maintenance histories and failures such that their individual impacts are not as expected. Then, individual BMP effects interact with landscape-scale processes (e.g., hydrologic connectivity) such that their impacts upon downgradient pollution (e.g., at a watershed pollution) is also uncertain. Incomplete information about those prcoesses or conditions, uncertain scientific parameters and alternative representations of loading, transport and treatment further affect predictions. These uncertainties matter when interpreting an expected reduction, the likelihood of reaching a target, or the apparent advantage of one implementation strategy over another. 


## Ensemble analysis

The framework combines ensembles of **physical BMP inventories** with ensembles of **model formulations**, with ensembles of **formulation parameter sets**, and ensembles of **replicate evaluations within each inventory–formulation–parameter-set combination** (a replicate holds those inputs fixed). 

Ensemble analysis describes distributions of environmental responses, changes from paired baselines, costs and target attainment. Conditional summaries and a descriptive variance partition help examine variation among inventories and parameter sets, their interaction, and variability among replicates. Separate evaluations of the same retained inventories under different formulations help test whether conclusions depend on scientific representation. An observed, planned or optimized inventory can also serve as a fixed benchmark. Costs are counted once per physical inventory; scientific responses are counted once per evaluation.

Two figures in the [uncertainty analysis and experimental design guide](docs/uncertainty_analysis.md) illustrate the approach:

- **[Framework summary](docs/uncertainty_analysis.md#framework-summary-figure).** Two hypothetical strategies generate inventories with different practice mixes and locations. The same inventories branch through both formulations, their own parameter sets and nested replicate sets.
- **[Ensemble analysis](docs/uncertainty_analysis.md#ensemble-analysis-figure).** The resulting costs, pollutant reductions, conditional replicate distributions and budget–target relationships show how uncertainty can change the comparison of strategies.

## Quick start

From the repository root, use Python 3.10 or later. These commands install the bundled water-quality models and plotting dependencies, run a small East Fork study in a fresh directory, and report the results:

```bash
python -m pip install -e ".[native]"
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke
basin-bmp-report outputs/east_fork_smoke
```

This run evaluates three physical inventories for each of two strategies. Open `outputs/east_fork_smoke/report/decision_report.json` for numerical results and `report/figures/plot_index.json` inside the study directory for the plots. The [East Fork tutorial](examples/east_fork/readme.md) includes four water-quality configurations and the larger 3,000-evaluation experiment. The [independent tutorial](examples/independent/readme.md) uses the `reporting` extra and a two-parcel recharge evaluator. For the model-independent core alone, install with `python -m pip install -e .`.

## Framework guides

A study connects generated or saved physical inventory ensembles to one scientific evaluation definition. The streaming runner can generate inventories from a strategy or read a completed saved ensemble; both sources support parallel evaluations, checkpointing and the same record-retention choices. Retain inventories once and reuse them across formulations without regenerating placements, designs or costs. The serial decoupled commands remain available for separate inventory/evaluation files and new post hoc analysis criteria. See [source choices and inventory reuse](docs/study_execution.md#reuse-identical-inventories). The following directory describes every framework guide in `docs/`.

| Guide | Scope |
|---|---|
| [Uncertainty analysis and experimental design](docs/uncertainty_analysis.md) | Uncertainty dimensions, terminology, both conceptual figures, formulation-specific parameter sets, replicates, controlled experiments, sampling scopes and variance interpretation. |
| [Inventory generation and GIS inputs](docs/standalone_generation.md) | Eligibility, relative selection weights, designs, costs and stopping rules; parcel and sub-parcel feature inputs, connectivity, physical inventory schema and GIS exports. |
| [Model integration and inventory evaluation](docs/model_integration.md) | Evaluator interface, scientific inputs and metrics, paired baselines, state/resource ownership, externally specified inventories and optional per-BMP attribution. |
| [Study execution and run integrity](docs/study_execution.md) | Generated and saved inventory sources, study/evaluation configuration, run and report commands, execution and retention choices, checkpoints, resume and provenance. |
| [Ensemble analysis and graphical reporting](docs/ensemble_analysis.md) | Output summaries, implementation frequencies, target and budget attainment, cost effectiveness, strategy comparisons, plot families and attributed trajectories. |
| [Development and verification](docs/development.md) | Source organization, extension points, contributor tests, packaging, reproducibility evidence, release checks and migration references. |

## Bundled annual water-quality models

Both bundled formulations evaluate fixed physical inventories and share a native annual workflow that interleaves BMP placement, load response and cost accounting. These references cover the science, data and execution specific to those implementations.

| Guide | Scope |
|---|---|
| [Annual model formulations](docs/bundled_models/model_overview.md) | Statistical and PLET/RUSLE equations, load generation, runoff, erosion, pathways, delivery and preparation of scientific inputs. |
| [BMP processes](docs/bundled_models/bmp_simulation.md) | Treatment fractions, efficiency and failure, sequential treatment of remaining loads, wetlands and grassed waterways. |
| [Configuration and input/output reference](docs/bundled_models/input_output_reference.md) | Formulation YAML, GeoPackage/CSV schemas, units, fixed and stochastic input specifications, inheritance and output fields. |
| [Animal feeding operations](docs/bundled_models/animal_feeding_operations.md) | Concentration-increment and mass-based manure calculations, feedlots, receiving-field selection, source-targeted recovery, costs, input tables and illustrative datasets. |
| [Annual execution, replay and validation](docs/bundled_models/annual_execution.md) | Fixed-inventory evaluation and native sequential execution, shared science, supported features, random streams, replay, integrity and scientific validation needs. |
| [Parcel connectivity preparation](docs/bundled_models/create_parcel_down.md) | Preparing immediate downstream relationships from a digital elevation model and checking the resulting parcel network. |
| [Historical annual ensemble analysis](docs/bundled_models/ensemble_analysis.md) | Offline target, strategy, sensitivity and trace analyses for saved native annual result ensembles. |

For a reproducible analysis, retain the strategy, input landscape, evaluator and scientific assets, seeds, manifests, software environment and repository revision. [Contributing](contributing.md) · [License](license.md)
