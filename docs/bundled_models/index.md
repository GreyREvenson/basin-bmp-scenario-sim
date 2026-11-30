# Bundled annual scientific models and coupled BMI evaluation

[Core documentation](../index.md) | [Project overview](../../readme.md)

The optional annual scientific implementations model parcel and outlet pollutant loads. They use feedback-dependent sequential implementation and a numeric annual BMI contract; they are not the independent inventory evaluation interface. Install `python -m pip install -e ".[native]"` and consult the [East Fork examples](../../examples/east_fork/readme.md) to run them. The statistical model takes supplied parcel loads and uncertainty distributions; the PLET/RUSLE model estimates annual loads with hydrology, concentrations and optional erosion calculations. Neither is a continuous watershed solver.

| Reference | Purpose |
|---|---|
| [Scientific concepts](model_overview.md) | Annual load, pathways and routing assumptions |
| [Statistical formulation](statistical_mode.md) | User-supplied pollutant load distributions |
| [PLET/RUSLE formulation](plet_rusle_mode.md) | Annual hydrologic and sediment equations |
| [BMP response and routing](bmp_simulation.md) | Sequential effects and treatment accounting |
| [AFO concentration increment](animal_feeding_operations.md), [mass-based AFO](afo_mass_based.md) | Manure and feedlot loading methods |
| [AFO example schema](afo_example_geopackage_reference.md), [example metadata](afo_example_metadata.md) | Synthetic AFO example inputs and provenance |
| [Configuration](configuration.md), [input and output reference](input_output_reference.md), [distributions](input_distributions.md) | Native model schemas and uncertainty inputs |
| [Parcel connectivity](create_parcel_up_usgs.md) | DEM-derived drainage preparation |
| [Annual BMI and backends](backend_bmi.md), [coupled architecture](framework_architecture.md) | Coupled execution and external annual model integration |
| [Coupled ensemble analysis](ensemble_analysis.md) | Pollutant-specific decision support and sensitivity |
| [Run integrity](run_integrity.md), [scientific validation](reproducibility_validation.md), [release evidence](release_verification.md) | Reproducibility and scientific/technical verification |

These models have not yet been adapted to consume independently generated physical inventories. For arbitrary scalar environmental responses and model integration without annual pollutant assumptions, use [independent evaluation](../inventory_evaluation.md).
