# BASIN-BMP-SCENARIO-SIMulator

`basin-bmp-scenario-sim` generates spatially explicit, stochastic realizations of individual best management practice (BMP) implementations under user-defined management strategies. Inventories can be generated without a scientific model, or BMP implementation can be evaluated through the coupled annual model framework.

**Generate only:** use the [standalone BMP inventory generator](docs/standalone_generation.md) to create ensembles of physical placements and designs with optional costs, without specifying pollutants, efficiencies, or a load-generation mode. Use [independent inventory evaluation](docs/inventory_evaluation.md) to evaluate the same inventories with deterministic, parameter-perturbed, or stochastic models and summarize arbitrary declared environmental metrics. Use [controlled uncertainty experiments](docs/uncertainty_experiments.md) to distinguish implementation variation, epistemic parameter uncertainty and repeated scientific variability, including generalized target attainment. The existing coupled scientific implementations and their annual pollutant-load contract are described below.

The model is a Monte Carlo scenario framework for annualized parcel and outlet **loads**. In code and some internal data structures, the evolving parcel-scale quantities updated during BMP application are referred to as **`load_rates`**. In this README, **loads** are treated as the primary scientific and output quantities, while **`load_rates`** refers to the current annualized parcel/pathway pollutant quantities tracked through the scenario engine.

The bundled annual scientific models are **not** continuous hydrologic or water-quality models. It represents annual pollutant generation and BMP effects at the parcel scale and routes those loads to configured outlets.

## Scientific purpose

The model is intended for watershed planning and uncertainty analysis. It uses Monte Carlo simulation to generate many plausible basin-wide BMP implementation scenarios, propagate uncertain inputs through each scenario, and evaluate the resulting parcel- and outlet-scale pollutant loads, costs, and target attainment.

The model is designed to answer questions such as:

- How variable are expected pollutant reductions across plausible BMP portfolios?
- How often does a given implementation strategy meet an outlet load-reduction target?
- How do uncertainty in baseline pollutant generation and BMP performance affect predicted outcomes?
- How do implementation limits such as BMP count or cost change the distribution of outcomes?

The simulator is annualized rather than continuous. It does not directly simulate sub-daily hydrology, channel hydraulics, in-stream nutrient transformation, groundwater travel times, sediment storage or remobilization within the channel network, or mechanistic BMP performance through time. Those processes must be represented indirectly through input assumptions, routing factors, or complementary models where needed.

## Two load-generation modes

The model provides two alternative ways to establish baseline parcel pollutant loads.

| Feature | Default statistical mode | `plet_rusle` mode |
|---|---|---|
| Baseline pollutant generation | User supplies parcel pollutant load-rate values/distributions | Model calculates loads from PLET-style hydrology, concentrations, and optional RUSLE |
| Statistical parcel input | `input_pollutant_load_rate` table in `parcels.gpkg` | Not used |
| Pollutant pathways | User-defined | Fixed to `surface` and `subsurface` |
| Runoff and infiltration modeled | No | Yes |
| Curve Number | Not used | Required user input by land-cover × HSG pairing |
| Infiltration fraction | Not used | Required user input by land-cover × HSG pairing |
| Sediment/TSS | User-supplied parcel pollutant input | RUSLE when complete RUSLE inputs are supplied, otherwise concentration-based TSS may be used |
| BMP efficiency coverage | Required for every active pathway | `surface` required; missing correctly labeled `subsurface` defaults to 0 with logging |

The default statistical mode is appropriate when parcel pollutant quantities are already available from monitoring, another model, literature, calibration, or expert judgment. The `plet_rusle` mode is appropriate when baseline loads should be generated internally from PLET-style runoff and infiltration calculations and, optionally, RUSLE sediment generation.

## Core terminology

### Concentration

Concentration is pollutant mass per unit water volume, for example `mg/L`. Concentrations are used explicitly by `plet_rusle` to calculate runoff-derived and infiltration-derived nutrient loads.

### Load

A load is pollutant mass over the modeled annual period. Parcel and outlet outcomes are reported as loads. BMP application updates parcel/pathway quantities over time, and later BMPs operate on the remaining load after earlier BMPs.

### `load_rates`

Some code paths and internal representations use `load_rates` for the current annualized parcel/pathway pollutant quantities being updated during scenario execution. In user-facing scientific terms, these are the evolving parcel/pathway pollutant quantities that drive parcel and outlet load accounting.

### Pathway

A pathway partitions a parcel pollutant quantity into components that may respond differently to BMPs.

In **statistical mode**, pathway labels are user-defined bookkeeping categories and may represent concepts such as surface runoff, shallow subsurface flow, tile drainage, groundwater, or another user-defined transport category.

In **`plet_rusle` mode**, pathway meanings are fixed:

- `surface` — runoff-derived load plus sediment-associated pollutant load where applicable
- `subsurface` — infiltration/groundwater-derived non-TSS load

Earlier shallow and deep subsurface splits are **not** part of the production `plet_rusle` pathway representation. Do not interpret other diagnostic quantities as additional production pathways.

## Standardized uncertain-input format

Numeric inputs use a common value/distribution convention. Depending on the table, an input may be specified as:

- a fixed `value`
- `mean` + `sd`, optionally with `min`/`max` bounds
- the legacy `min` + `mean` + `max` form
- `min` + `max` for a uniform distribution
- `min` + percentile columns such as `p05`, `p50`, `p95` + `max`

Parcel-indexed inputs may use `pid IS NULL` as a default and provide parcel-specific integer-PID overrides. This can greatly reduce duplication when many parcels share assumptions.

## Installation and CLI

Install the core inventory generation and independent evaluation framework with
`python -m pip install -e .`. For the bundled annual models, coupled BMI workflows,
geospatial inputs and native output tooling, install the optional `native` extra:

```bash
python -m pip install -e ".[native]"
```

The importable package is `basin_bmp_sim`, with its source at
`src/basin_bmp_sim/`. Use the installed `basin-bmp-sim` command, or
`python -m basin_bmp_sim.execution.cli`. The previous root-level
`run_model.py` entry point and `src.*` imports have been removed.

## Quick start

The following YAML snippets are schematic; file names are placeholders, not the bundled East Fork example paths. A model run requires common spatial and routing inputs, pollutant and BMP definitions, a BMP-efficiency table, a load-generation configuration, and at least one scenario stopping condition.

Example command:

    basin-bmp-sim config.yaml

Both modes use consolidated parcel and outlet GeoPackages:

    domain: ../domain/domain.gpkg
    parcels: ../parcels/parcels.gpkg
    outlets: ../outlets/outlets.gpkg

    pollutants: [TN, TP, TSS]
    cps: [340, 329, 590]

    bmp_efficiency: ../bmps/bmp_efficiency.csv

    n_scenarios: 1000
    bmp_limit_n: 200

In statistical mode, parcel loads come from `input_pollutant_load_rate` in the parcel package or inherited HUC/domain inputs. PLET/RUSLE mode is enabled explicitly:

    load_generation:
      mode: plet_rusle

Model variables come from dedicated `input_*` tables. Curve number and infiltration fraction are user-owned tables (`input_curve_number` and `input_infiltration_fraction`), and surface/subsurface concentrations are stored separately. In either load mode, parameters can also come from the domain GeoPackage or an optional HUC GeoPackage:

    huc_parameters: ../hucs/huc12s_plet_deterministic.gpkg

### Parcel, HUC, and domain parameters

Parameters resolve independently with precedence **parcel-specific row > assigned-HUC row > domain row > NULL-pid parcel default**. All scopes use the same table names and fixed/distribution columns. The domain package represents one run-wide domain. A selected HUC package contains one HUC level (2 through 16 digits, even lengths), with a spatial `hucs` layer keyed by text `huc_id`. Existing `huc12` packages remain supported; `plet_forcing` is a deprecated alias for `huc_parameters`. Inherited distributions share one draw per source row per scenario. See the [input reference](docs/input_output_reference.md#huc-and-domain-parameter-geopackages) for schemas and assignment rules.

See the docs below for complete examples and mode-specific requirements.

## Documentation

Use the [documentation index](docs/index.md) for the maintained user,
scientific and developer guides. Start with the
[East Fork examples](examples/east_fork/readme.md) for runnable configurations.
For model-neutral selected-backend runs, see [BMI and backend operation](docs/backend_bmi.md)
and [ensemble analysis](docs/ensemble_analysis.md). The [framework architecture](docs/framework_architecture.md)
explains the current package layout and extension boundaries; the
[run integrity guide](docs/run_integrity.md) explains output and checkpoint safety.
Historical phase notes are retained separately under [development history](docs/history/index.md).

## Required inputs at a glance

Inputs shared by both modes generally include:

- watershed/domain geometry
- one consolidated parcel GeoPackage containing parcel geometry, parcel-to-outlet relationships, and mode-specific parcel tables
- one consolidated outlet GeoPackage containing outlet geometry and optional outlet statistics
- modeled pollutants
- configured BMP or conservation-practice CPS codes
- BMP-efficiency statistics
- number of Monte Carlo scenarios
- a BMP-count limit, cost limit, or both

Load-generation-specific inputs differ substantially between the two modes. See [Configuration reference](docs/configuration.md).

## Outputs

The model writes scenario-level and aggregated results to the configured `outputs` directory, which must be new or empty. Current canonical outputs include per-BMP records, per-parcel results, scenario metrics, outlet trajectories, logs, plots, and, when `plet_rusle` is used, load-generation diagnostic records.

See [Input and output reference](docs/input_output_reference.md) for details.

## Reproducibility

Set `random_seed` in the YAML configuration or use the CLI `--seed` option. The base seed is used to spawn scenario-specific child seeds so a run can be reproduced when the same code, inputs, configuration, and seed are used.

For reproducible scientific analyses, archive or record:

- the repository commit or release
- the configuration YAML
- all input data files, including the parcel GeoPackage
- the random seed
- the Python environment and dependency versions
- the generated logs
- the canonical outputs

## Scientific scope and limitations

The model is a scenario and uncertainty framework, not a substitute for a calibrated process-based watershed model where detailed temporal hydrology, water-quality transformation, or in-stream processes are required. Results depend on the validity of the supplied probability distributions, pathway definitions, BMP efficiencies, routing assumptions, and, in `plet_rusle` mode, the PLET/RUSLE parameterization, including the user-supplied Curve Number and infiltration-fraction assumptions.

BMP efficiencies are applied serially to the current remaining load. Parcel-to-outlet routing may use optional dedicated delivery-ratio `input_*` tables keyed by parcel and outlet, but the simulator does not independently resolve all physical fate and transport processes between a parcel and an outlet.

When both BMP-count and cost limits are configured, the scenario uses an OR stopping rule: no additional BMPs are added once either limit has been reached or exceeded.

Model outputs should therefore be interpreted as conditional on the selected model structure and input assumptions.

## Citation

When using the model in scientific or technical work, identify the repository and the exact version, release, or Git commit used for the analysis.

## Animal feeding operations and manure application (optional)

In `plet_rusle` mode, set `animal_operations: path/to/afo.gpkg` to add PLET-style
feedlot runoff and explicit or sampled manure-receiving parcels. Feedlot-only
BMP codes are identified with `feedlot_bmp_cps`. Input tables, selection
semantics, examples, and limitations are described in
[docs/animal_feeding_operations.md](docs/animal_feeding_operations.md).


Optional mass-based manure production, allocation and annual TN/TP surface
export is available in both PLET/RUSLE and statistical modes. See
[docs/afo_mass_based.md](docs/afo_mass_based.md) for a reproducible example.
