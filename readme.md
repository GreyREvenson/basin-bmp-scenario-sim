# Basin BMP Simulation Framework

`basin-bmp-sim` is a **model-agnostic Python framework for uncertainty analysis in watershed best management practice (BMP) planning**. It generates ensembles of spatially explicit BMP inventories and evaluates their environmental effects under alternative model formulations, parameter sets and stochastic response replicates. The software separates the description of the BMPs to be installed from the models that predict their effects. A saved inventory can therefore be evaluated by several compatible models. 

The framekwork is currently bundled with statistical and PLET/RUSLE model formulations that estimate annual pollutant export at parcels and watershed outlets. However, alternative user-supplied formulations could use other process representations, spatial or temporal scales, or environmental response variables. 

## What a study represents

1. **Implementation.** A strategy defines eligible sites, practices, selection weights, design rules and stopping conditions. Under voluntary adoption, the same strategy can produce inventories that differ in practice mix, location, size and cost. An observed inventory, a plan developed with producers or an optimized layout can also be evaluated as a fixed benchmark.
2. **Watershed response.** Each formulation evaluates the same physical inventories using its own parameter sets. A response replicate holds the inventory, formulation and parameter set fixed while the evaluator samples the processes it represents. For example, a parameter set can specify a BMP failure probability, while each replicate draws which installed practices fail and the load they receive.
3. **Ensemble analysis.** Outputs include distributions of loads and changes from paired baselines, variation among inventories and parameter sets, and the fraction of evaluations meeting environmental targets at a given cost. Counting costs once per inventory and responses once per evaluation preserves the distinction between implementation and scientific uncertainty.

The [experimental design figure](docs/concepts.md#design-an-experiment-before-sampling) follows two hypothetical strategies through the model branches. The [ensemble analysis figure](docs/ensemble_analysis.md#reading-the-ensemble-analysis-figure) shows what can be learned from the same inventories when predictions differ between formulations.

## Quick start

From the repository root, use Python 3.10 or later. The following commands install the bundled water-quality models and plotting dependencies, run a small East Fork study in a fresh directory, and report the results.

```bash
python -m pip install -e ".[native]"
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke
basin-bmp-report outputs/east_fork_smoke
```

This run evaluates three physical inventories for each of two strategies. Open `outputs/east_fork_smoke/report/decision_report.json` for the numerical results and `report/figures/plot_index.json` inside the study directory for the plots. The [East Fork guide](examples/east_fork/readme.md) includes four water-quality configurations and the larger 3,000-evaluation experiment. The [independent tutorial](examples/independent/readme.md) uses the `reporting` extra and a two-parcel recharge evaluator. For the model-independent core alone, install with `python -m pip install -e .`.

## Framework guides

A study configuration connects physical strategies to a scientific evaluator. Decoupled execution writes inventories for reuse across formulations. Streaming execution supports parallel evaluations, checkpointing and configurable record retention. The guides below cover the design, execution and interpretation of both workflows.

| Methods and scientific interfaces | What the guide covers |
|---|---|
| [Documentation index](docs/index.md) | Starting points by task, with routes to tutorials, framework guides and bundled model references. |
| [Concepts and experimental design](docs/concepts.md) | The physical inventory as an experimental unit, voluntary adoption, fixed plans and the illustrated ensemble design. |
| [Terminology](docs/terminology.md) | Definitions of strategy, inventory, formulation, parameterization and replicate, with their configuration and source-code counterparts. |
| [Uncertainty experiments](docs/uncertainty_experiments.md) | Scientific interpretations of uncertainty, parameter sampling, replicate seeds and the finite-grid variance partition. |
| [Standalone inventory generation](docs/standalone_generation.md) | How eligibility, selection weights, physical designs, costs and stopping rules determine an inventory. |
| [GIS workflow](docs/gis_workflow.md) | GeoPackage inputs, parcel IDs, drainage relationships, geometric measurements and joining results back to maps. |
| [Inventory evaluation](docs/inventory_evaluation.md) | How to configure metrics and paired baselines, evaluate saved or externally specified inventories, and interpret response records. |
| [Model integration](docs/model_integration.md) | How to implement a compatible evaluator, declare scientific inputs, manage model state and optionally return per-BMP impacts. |

| Execution, outputs and development | What the guide covers |
|---|---|
| [Study execution](docs/study_execution.md) | Study, strategy and evaluation YAML roles, the run and report commands, and the completed study directory. |
| [Advanced commands](docs/advanced_commands.md) | Individual generation, evaluation, analysis and plotting commands, including reuse of inventories across formulations. |
| [Streaming execution](docs/streaming_execution.md) | Worker processes, summary and detailed retention, online statistics and restart from committed batches. |
| [Ensemble analysis](docs/ensemble_analysis.md) | The illustrated cost and response comparisons, conditional summaries, target attainment and strategy contrasts. |
| [Graphical reporting](docs/graphical_reporting.md) | How to locate and interpret generated plots, including distributions, attributed implementation trajectories and budget curves. |
| [Run integrity](docs/run_integrity.md) | Input fingerprints, output ownership, provenance and the conditions for reproducing or resuming a run. |
| [Framework architecture](docs/framework_architecture.md) | Responsibilities and extension points of the generation, execution, evaluation, analysis and output packages. |
| [Source migration](docs/source_migration.md) | Earlier imports and commands, current replacements, and compatibility of saved results and replay records. |
| [Developer verification](docs/release_verification.md) | Commands for regression tests, runnable examples, water-quality integration checks and wheel verification. |
| [Release evidence](docs/release_evidence.md) | How to collect and interpret evaluator repeatability, process lifecycle and cross-platform study evidence. |

## Bundled annual water-quality models

Both bundled formulations can evaluate a fixed inventory. They also share a native annual workflow that interleaves BMP placement, load response and cost accounting. The following references cover the assumptions, data and outputs specific to those implementations.

| Formulations, inputs and BMP processes | What the guide covers |
|---|---|
| [Bundled model index](docs/bundled_models/index.md) | Routes through the annual science, configuration, execution and validation guides. |
| [Annual model overview](docs/bundled_models/model_overview.md) | Load rates, transport pathways and delivery from parcels to outlets in the annual calculations. |
| [Statistical load formulation](docs/bundled_models/statistical_mode.md) | Supplied parcel load rates, spatial inheritance and the allocation of loads to pathways. |
| [PLET/RUSLE formulation](docs/bundled_models/plet_rusle_mode.md) | Hydrologic inputs, runoff, pollutant loading and erosion calculations. |
| [BMP simulation](docs/bundled_models/bmp_simulation.md) | Treatment fractions, efficiency, failure and sequential application of practices to remaining loads. |
| [Annual configuration](docs/bundled_models/configuration.md) | Formulation YAML, scientific input paths, execution settings and optional processes. |
| [Input and output reference](docs/bundled_models/input_output_reference.md) | Required GeoPackage tables, CSV inputs, units and annual output fields. |
| [Input distributions](docs/bundled_models/input_distributions.md) | Accepted numeric specifications, inheritance, shared draws and sampling across realizations. |
| [Parcel connectivity](docs/bundled_models/create_parcel_down.md) | Preparing the immediate downstream parcel table from a digital elevation model and checking the resulting network. |

| Animal feeding operations | What the guide covers |
|---|---|
| [Animal feeding operations and manure exposure](docs/bundled_models/animal_feeding_operations.md) | Operations, receiving-field assignments and the PLET concentration-increment approach. |
| [Mass-based manure and feedlot loading](docs/bundled_models/afo_mass_based.md) | Animal nutrient production, manure handling, field export and the optional runoff adjustment. |
| [Example GeoPackage reference](docs/bundled_models/afo_example_geopackage_reference.md) | Which operation, animal, field and hydrology tables each synthetic example contains. |
| [Example metadata](docs/bundled_models/afo_example_metadata.md) | How to interpret example point locations, row notes, units and coefficient provenance. |

| Annual execution and verification | What the guide covers |
|---|---|
| [Fixed-inventory water-quality evaluation](docs/bundled_models/independent_inventory.md) | How to apply the bundled evaluator to compatible inventories, configure scientific inputs and obtain outlet responses. |
| [Annual execution and replay](docs/bundled_models/annual_execution.md) | Running the native annual workflow, preserving execution order and replaying completed realizations. |
| [Annual architecture](docs/bundled_models/framework_architecture.md) | The kernels shared by fixed-inventory and sequential evaluation, along with model state and source ownership. |
| [Historical annual ensemble analysis](docs/bundled_models/ensemble_analysis.md) | Offline target, strategy, sensitivity and trace analyses for previously saved annual result ensembles. |
| [Annual run integrity](docs/bundled_models/run_integrity.md) | Output directories, provenance and replay safeguards for native annual runs. |
| [Reproducibility and scientific validation](docs/bundled_models/reproducibility_validation.md) | Seed behavior, input checks, outlet mass accounting, structural assumptions and scientific validation needs. |

For a reproducible analysis, retain the strategy, input landscape, evaluator and scientific assets, seeds, run manifests, software environment and repository revision. [Contributing](contributing.md) · [License](license.md)
