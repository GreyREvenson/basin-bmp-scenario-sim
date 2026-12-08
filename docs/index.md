# Documentation

[Project overview](../readme.md) | [Experimental design figure](concepts.md#design-an-experiment-before-sampling) | [Ensemble analysis figure and interpretation](ensemble_analysis.md#reading-the-ensemble-analysis-figure)

For an introduction to the experiment, start with the design and analysis figures above. For executable configurations, use the tutorials below. The reference guides cover the model-independent software first, followed by the bundled scientific formulations.

| I want to… | Start here |
|---|---|
| Compare the costs and water-quality outcomes of East Fork strategies | [East Fork studies](../examples/east_fork/readme.md) includes a six-evaluation installation check and a 3,000-evaluation stochastic example. |
| Try the workflow with a small custom evaluator | [Independent tutorial](../examples/independent/readme.md) follows 12 physical inventories through a crossed scientific experiment. |
| Configure and run my own study | [Study execution](study_execution.md) explains the study, strategy and evaluation inputs, retention and restart. |
| Interpret or regenerate a completed report | [Graphical reporting](graphical_reporting.md) connects the decision report and figure index to the data retained by the study. |

## Core framework

| Guide | Purpose |
|---|---|
| [Concepts and experimental design](concepts.md) | Implementation strategies, inventories, model-independent evaluation and uncertainty |
| [Terminology and source organization](terminology.md) | Canonical scientific terms, configuration roles, Python names and compatibility |
| [BMP inventory generation](standalone_generation.md) | Strategy schema, eligibility, physical designs, costs and export |
| [GIS workflow](gis_workflow.md) | GeoPackage ingestion, geometry, eligibility and GIS join tables |
| [Model integration](model_integration.md) | Callable evaluator contract, required declarations, external programs and resource lifetime |
| [Independent scientific evaluation](inventory_evaluation.md) | Model factory, response schema, baselines, and Python API |
| [Uncertainty and controlled experiments](uncertainty_experiments.md) | Classifications, sampling scopes, crossed and nested designs |
| [Study execution](study_execution.md) | Primary two-command interface |
| [Advanced commands](advanced_commands.md) | Decompose study execution, analyze and plot existing runs |
| [Streaming execution](streaming_execution.md) | Configurable retention, online statistics, parallelism and restart |
| [Graphical reporting](graphical_reporting.md) | Attributed cumulative trajectories, budget curves, distributions, variance and strategy trade-offs |
| [Ensemble analysis](ensemble_analysis.md) | Summary statistics, targets, contrasts and interpretation |
| [Run integrity](run_integrity.md) | Output safety, reproducibility and provenance |
| [Framework architecture](framework_architecture.md) | Component boundaries and extension guidance |
| [Developer verification](release_verification.md) · [Release evidence](release_evidence.md) | Regression tests, executable examples, packaging and cross-platform evidence |

## Optional scientific implementations

The [bundled annual model reference](bundled_models/index.md) describes the water-quality formulations, their scientific equations, inputs and outputs. Use the [fixed-inventory evaluation guide](bundled_models/independent_inventory.md) to evaluate physical inventories with these formulations. For changes to earlier Python imports or stored annual results, see the [source migration reference](source_migration.md).
