# Bundled annual model formulations

[Core documentation](../index.md) | [Project overview](../../readme.md)

The optional statistical and PLET/RUSLE formulations calculate annual parcel
and outlet pollutant loads for the framework's water-quality application.
Each has deterministic and stochastic example parameterizations. The
statistical formulation uses supplied parcel load statistics; PLET/RUSLE
estimates annual loads using hydrology, concentrations and optional erosion
calculations. Neither is a continuous watershed solver.

The primary [East Fork studies](../../examples/east_fork/readme.md) use
`basin-bmp-run` and `basin-bmp-report` with a fixed-inventory scientific
evaluator, including compatible animal feeding operation inputs. The optional
`basin-bmp-sim` command retains native sequential execution and detailed
scientific diagnostics through direct Python calls. Install
`python -m pip install -e ".[native]"` for these bundled formulations.

| Reference | Purpose |
|---|---|
| [Scientific concepts](model_overview.md) | Annual load, pathway and routing assumptions |
| [Statistical formulation](statistical_mode.md) | Supplied pollutant load distributions |
| [PLET/RUSLE formulation](plet_rusle_mode.md) | Annual hydrologic and sediment equations |
| [BMP response and routing](bmp_simulation.md) | Sequential effects and treatment accounting |
| [AFO concentration increment](animal_feeding_operations.md), [mass-based AFO](afo_mass_based.md) | Manure and feedlot loading methods |
| [AFO example schema](afo_example_geopackage_reference.md), [example metadata](afo_example_metadata.md) | Synthetic AFO inputs and provenance |
| [Configuration](configuration.md), [input/output reference](input_output_reference.md), [distributions](input_distributions.md) | Annual input schemas and uncertainty inputs |
| [Parcel connectivity](create_parcel_up_usgs.md) | DEM-derived drainage preparation |
| [Fixed-inventory evaluation](independent_inventory.md) | Evaluate the same physical inventories with alternative annual formulations |
| [Annual execution and replay](annual_execution.md), [annual architecture](framework_architecture.md) | Direct native sequencing, saved replay and source ownership |
| [Completed annual ensemble analysis](ensemble_analysis.md) | Analysis of retained annual result JSON |
| [Run integrity](run_integrity.md), [reproducibility](reproducibility_validation.md), [release evidence](release_verification.md) | Provenance and scientific/software verification |

For another water-quality model, or another environmental response, use the
[general model integration contract](../model_integration.md). Such an evaluator
owns its model execution and output extraction; BMI and the native annual
internal state are not requirements.
