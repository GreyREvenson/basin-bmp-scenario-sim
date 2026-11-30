# Documentation

Start with the [README](../readme.md) and the [East Fork examples](../examples/east_fork/readme.md). These are maintained guides for the current framework; they supersede the archived development records.

| Topic | Guide |
|---|---|
| Generate BMP inventories without a model | [Standalone generation and export](standalone_generation.md) |
| Evaluate physical inventories with independent models | [Independent scientific evaluation](inventory_evaluation.md) |
| Controlled uncertainty experiments | [Uncertainty classification, sampling and analysis](uncertainty_experiments.md) |
| Run the coupled model | [Configuration](configuration.md), [example runs](../examples/east_fork/readme.md) |
| Scientific model | [Model overview](model_overview.md), [statistical](statistical_mode.md), [PLET/RUSLE](plet_rusle_mode.md), [BMP response and routing](bmp_simulation.md) |
| Animal feeding operations | [Concentration increment](animal_feeding_operations.md), [mass based](afo_mass_based.md), [example schema](afo_example_geopackage_reference.md), [example provenance](afo_example_metadata.md) |
| Input and output schemas | [Reference](input_output_reference.md), [distributions](input_distributions.md), [parcel connectivity preparation](create_parcel_up_usgs.md) |
| Framework and extensions | [Architecture](framework_architecture.md), [annual BMI and backend operation](backend_bmi.md) |
| Decision support | [Ensemble analysis](ensemble_analysis.md) |
| Reproducibility and safety | [Run integrity](run_integrity.md), [scientific validation](reproducibility_validation.md) |
| Development and release | [Contributor guidance](../contributing.md), [verification](release_verification.md), [documentation review record](documentation_revision_plan.md) |
| Historical design and migration | [Development history](history/index.md) |

Model-specific equations, assumptions, and schema details remain in the topical
references rather than being duplicated in architecture or quick-start guides.
For a scientific analysis, retain the exact code, data, settings, seed and
software environment; technical compatibility alone does not validate science.
