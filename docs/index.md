# Documentation

[Project overview](../readme.md)

The framework was developed to help stakeholders assess the likelihood of meeting water-quality targets amid substantial uncertainty in BMP implementation and predicted watershed-scale response and separates physical implementation from scientific evaluation and decision support. The independent interface is generalizable to other environmental management problems. For water-quality applications, start with the [annual inventory evaluation guide](bundled_models/independent_inventory.md) or [East Fork watershed examples](../examples/east_fork/readme.md). For a minimal demonstration of the general core workflow, see the [runnable independent workflow tutorial](../examples/independent/readme.md), then use the references below.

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
| [Developer verification](release_verification.md) | Tests, packaging and scientific validation |

## Optional scientific implementations

The [bundled annual model reference](bundled_models/index.md) documents the water-quality formulations, their scientific equations, inputs and outputs, and [fixed-inventory evaluation](bundled_models/independent_inventory.md). It also documents the older BMI execution path while that path is being replaced. The primary evaluator contract requires neither a bundled annual model nor BMI; the migration scope is explained in [model integration](model_integration.md#migration-scope).

For the two-command interface to run all strategies and report their results, see [study execution](study_execution.md).
