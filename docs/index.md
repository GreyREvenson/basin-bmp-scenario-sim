# Documentation

[Project overview](../readme.md)

The framework separates physical BMP implementation from scientific evaluation and decision support. Start with the [runnable independent workflow tutorial](../examples/independent/readme.md), then use the references below.

## Core framework

| Guide | Purpose |
|---|---|
| [Concepts and experimental design](concepts.md) | Implementation strategies, inventories, model-independent evaluation and uncertainty |
| [BMP inventory generation](standalone_generation.md) | Strategy schema, eligibility, physical designs, costs and export |
| [Independent scientific evaluation](inventory_evaluation.md) | Model factory, response schema, baselines, and Python API |
| [Uncertainty and controlled experiments](uncertainty_experiments.md) | Classifications, sampling scopes, crossed and nested designs |
| [Ensemble analysis](ensemble_analysis.md) | Summary statistics, targets, contrasts and interpretation |
| [Run integrity](run_integrity.md) | Output safety, reproducibility and provenance |
| [Framework architecture](framework_architecture.md) | Component boundaries and extension guidance |
| [Developer verification](release_verification.md) | Tests, packaging and scientific validation |

## Optional scientific implementations

The [bundled annual models and BMI reference](bundled_models/index.md) documents a separate feedback-dependent execution path, its scientific equations, inputs, outputs, technical certification and real-data examples. No bundled annual model is required for the core independent workflow.
