# Source and execution migration

[Documentation index](index.md) | [Architecture](framework_architecture.md) | [Terminology](terminology.md)

The maintained execution paths now use direct calls instead of BMI mechanics. General
model integrations use the whole-inventory evaluator contract, and the bundled
native annual workflow directly coordinates its placement and scientific
components. The primary study commands and scientific output schemas remain
available; several internal imports and the former selected-backend API change.

## Apply the update and keep the two primary commands

After applying the patch, reinstall from the repository root so installed
commands and package contents reflect the changed source layout:

```bash
python -m pip install -e ".[native,dev]"
python -m pytest tests
```

Then run a study and produce its analyses/figures with the same two commands:

```bash
basin-bmp-run examples/east_fork/plet_rusle/stochastic/study.yaml outputs/plet_stochastic
basin-bmp-report outputs/plet_stochastic
```

Use a new output directory for a new run. Source paths and contents contribute
to execution fingerprints, so a partially completed run created by earlier
source cannot simply resume after this refactor. Finish it in its original
environment or start fresh. Preserve recorded provenance; do not edit hashes
to force checkpoint reuse. Compatible completed study outputs remain readable
and reportable under the existing manifest checks.

The study/evaluation/strategy organization is unchanged. The four primary
[East Fork input sets](../examples/east_fork/readme.md) remain self-contained,
with separate formulation and deterministic/stochastic parameterization
directories. The distribution is still `basin-bmp-sim`, Python imports still
start with `basin_bmp_sim`, and the repository name has not changed.

## Update evaluator configuration and custom imports

For the bundled annual scientific evaluator, use:

```yaml
factory: basin_bmp_sim.science.annual.evaluator:create_evaluator
input_files:
  model_config: formulation.yaml
```

The former `basin_bmp_sim.interfaces.annual_inventory_evaluator:create_evaluator`
factory is removed. The canonical path retains discovery of known nested
scientific assets. Other evaluators declare their complete input files and
directories explicitly.

The `implementation/` and `interfaces/` source packages are removed, without
compatibility forwarding modules. Update custom scripts using the exact
[import and symbol mapping table](#internal-python-imports).
The old `execution.monte_carlo_driver.Model` is now
`execution.annual.runner.AnnualEnsembleRunner`. Pending scientific requests use
`science.bmp_response.records.BMPResponseInputs`; completed replay values use
`PlacementReplayRecord` and `AnnualReplayRecord`. They have different roles:
scientific completion requires no economic cost, while the native coordinator
adds the actual sampled cost to its output record. This does not change costs
stored in physical inventories or treat unknown costs as known zero values.

## Internal Python imports

The paths below are relative to `basin_bmp_sim`.

| Previous internal name | Canonical owner |
|---|---|
| `implementation.strategy.ImplementationStrategy` | `bmp_generation.strategy.BMPStrategy` |
| `implementation.strategy_inputs`, `implementation.parcel_source` | `config.strategy`, `config.parcel_source` |
| `implementation.bmp_designs`, `placement_selection`, `eligibility`, `costs` | Corresponding `bmp_generation.designs`, `selection`, `eligibility`, `costs` modules |
| `implementation.sampling` | `common.sampling` |
| `bmp.sampling.efficiency` and scientific draws formerly in `implementation.coupled_generator` | `science.bmp_response.sampling` |
| `implementation.coupled_generator.CoupledImplementationGenerator` | `execution.annual.generation.AnnualPlacementGenerator` |
| `implementation.coupled_context.CoupledImplementationContext` | `execution.annual.context.AnnualPlacementContext` |
| `implementation.coupled_replay.CoupledReplayRecord` | `outputs.annual_replay.AnnualReplayRecord` |
| `implementation.coupled_replay.CoupledPlacementRecord` | `outputs.annual_replay.PlacementReplayRecord` for completed records; `science.bmp_response.records.BMPResponseInputs` for scientific requests |
| `science.model_context.ScenarioModelContext` | `science.annual.context.AnnualScientificContext` |
| `science.prepared_inputs.PreparedModelInputs` | `science.annual.inputs.PreparedAnnualInputs` |
| `science.formulations.annual_realization` | `science.annual.realization` |
| `interfaces.inventory_evaluation` | `contracts.evaluation` for declarations/validation; `execution.evaluation` for invocation/lifecycle |
| `interfaces.annual_inventory_evaluator:create_evaluator` | `science.annual.evaluator:create_evaluator` |
| `interfaces.uncertainty` | `config.experiments`, `execution.experiments` and `common.random_streams`, according to responsibility |
| `execution.input_provenance` | `common.provenance`, `config.evaluation` and `config.annual.assets`, according to responsibility |
| `execution.monte_carlo_driver.Model` | `execution.annual.runner.AnnualEnsembleRunner` |
| Top-level `reporting` modules | `analysis.reporting` renderers, `analysis.annual.bmp_summaries` numerical summaries and `outputs.annual_trajectories` persistence |
| Top-level `certification` modules | `verification` modules and verification-named functions |

## Decision-analysis Python imports

Custom scripts that called `analysis.uncertainty_experiment.parse_targets` or
`config.analysis.validate_objective` can import both functions from their
shared module. Both accept the metric declarations for the evaluation.

```python
from basin_bmp_sim.analysis.objectives import parse_targets, validate_objective
```

For direct callers of the analysis modules, the paths below are relative to
`basin_bmp_sim.analysis`.

| Previous module | Current module | Examples |
|---|---|---|
| `inventory_summary` | `evaluation_summaries` | `summarize_evaluations`, `summarize_metric_values` |
| `inventory_decisions` | `decision_support` | `implementation_summary`, `decision_summary` |
| `trajectories` | `attributed_trajectories` | `trajectory`, `parse_trajectory` |
| `response_grids` | `attributed_response_grids` | `parse_grids`, `report` |
| `uncertainty_experiment` | `experiment_analysis` | `summarize_experiment`, `compare_matched_evaluations` |

The `attributed` modules use the evaluator’s ordered contributions to the
completed inventory. Existing study YAML and report readers keep their
current field names, including `trajectories` and `response_grids`.

## PLET/RUSLE Python imports

The annual evaluator factory and the `plet_rusle_annual_v1` formulation ID
are unchanged. Custom Python scripts that imported internal PLET helpers can
use the following modules. Paths in the first column are relative to
`basin_bmp_sim.science`. Paths in the second column are relative to
`basin_bmp_sim.science.formulations.plet_rusle`.

| Previous module | Current module | Symbols |
|---|---|---|
| `plet_classification`, `plet_defaults`, `plet_rows` | `parameters` | Classification, scientific defaults and parcel overrides retain their function names. |
| `plet_sampling` | `sampling` | Parcel parameters, hydrology and concentration samplers. |
| `plet_initialization`, `formulations.plet_rusle` | `baseline` | `initialize_plet_rusle_state`, `initialize_plet_rusle_baseline`. |
| `plet_state` | `state` | `LoadState` is now `PletRusleState`. |
| `nutrients.surface_load_plet_emc` | `pathway_loads` | `calculate_plet_pathway_load_rates`. |
| `nutrients.surface_load_plet_emc` | `diagnostics` | `calculate_load_diagnostics`. |
| `diagnostics.load_parameter_records` | `diagnostics` | `model_parameter_records` is now `build_parameter_diagnostics`. |

For scripts that call a process directly, use the module paths below. Both
columns are relative to `basin_bmp_sim.science`.

| Previous module | Current module | What to import |
|---|---|---|
| `process_method_registry` | `formulations.methods` | `resolve_process_method`, `resolve_plet_process_methods`, `ProcessImplementation` and `PletProcessMethods` |
| `hydrology.runoff_plet_curve_number` | `hydrology.plet_runoff` | `plet_annual_surface_runoff_in` and the two public runoff-depth helpers |
| `hydrology.infiltration_plet_balance` | `hydrology.plet_infiltration` | `plet_annual_infiltration_in` |
| `sediment.soil_loss_rusle` | `sediment.rusle_delivery` | `rusle_sediment_load_rate_kg_ha_yr` |

Existing YAML files keep the formulation IDs `plet_rusle_annual_v1` and
`statistical_annual_v1`. The corresponding process IDs also retain their
spellings: `plet_curve_number`, `plet_balance`, `rusle`, `plet_emc` and
`statistical_pathway_loads`.

## Imports from the former constants module

For scripts that imported `basin_bmp_sim.domain.constants`, select the module
that defines the field, unit or scientific parameter you use. Module paths
below are relative to `basin_bmp_sim`.

| Previous symbols or families | Current module | Details |
|---|---|---|
| `CFG_*`, `CONFIG_PATH_KEYS`, `LOAD_MODE_*` | `config.keys` | YAML keys, path keys and load-generation settings. |
| `InputVariableSpec`, `INPUT_VARIABLE_SPECS`, `KNOWN_INPUT_TABLES`, `GPKG_*` | `config.annual.geopackage_schema` | GeoPackage table names and the registered model-input schema. |
| `COL_*` | `common.columns` | Shared table column names. |
| `DATA_*` | `domain.annual_input_keys` | Keys in the validated annual input mapping. |
| `UnitSpec`, conversion factors and unit specifications | `common.units` | Includes `FT_TO_M` and `LOAD_RATE_SPEC`. |
| `PhysicalDomain`, `FRACTION_DOMAIN` and other general intervals | `common.parameter_bounds` | Import `PhysicalDomain` by its new name, `ParameterBounds`. |
| `CN_DOMAIN`, `IA_RATIO_DOMAIN` | `common.parameter_bounds` | Numeric intervals for curve number and initial abstraction. |
| `PERCENTILE_PREFIX`, `DISTRIBUTION_STAT_ALIASES`, `DISTRIBUTION_NAMED_STATS` | `common.distributions` | Distribution summaries and accepted aliases. |
| `VERBOSE_LEVEL_NUM` | `common.logging` | Verbose logging level. |
| `BMP_CPS_NAME_MAP`, `CPS_CONSTRUCTED_WETLAND`, `CPS_GRASSED_WATERWAY` | `domain.practices` | Practice identifiers and names. |
| `DEFAULT_BUFFER_DEPTH_FT`, `DEFAULT_BMP_FAIL_REDUCTION` | `config.keys` | Default buffer depth (35 ft) and efficiency multiplier for a failed BMP (0.25). |
| Wetland and grassed waterway design statistics | `bmp_generation.designs` | Physical design defaults. |
| `MIN_BMP_SELECTION_COST_USD`, `PROB_EST_*`, `WETLAND_AREA_COST_CPS` | `bmp_generation.costs` | Cost and selection estimates. |
| `POLLUTANT_CANONICAL`, `POLLUTANT_ALIAS_MAP` | `science.pollutants` | Canonical pollutant labels and their aliases. |
| `AFO_*` | `science.afo.parameters` | Feedlot assumptions, seasonal phosphorus weights and species definitions. |
| `CURRENT_TIMESTEP_YEARS`, `PATHWAY_VALUES` | `science.annual.parameters` | Time and pathway conventions for the annual model. |
| PLET/RUSLE parameter names, requirements, classification and aliases | `science.formulations.plet_rusle.parameters` | Includes `PLET_PARAMETER_ALIASES`, `PLET_PATHWAY_VALUES` and `RUSLE_REQUIRED_INPUTS`. |
| `OUTPUT_LINEAR_LENGTH`, `OUTPUT_BUFFER_AREA`, `OUTPUT_PORTION_TREATED`, `OUTPUT_WETLAND_AREA`, `OUTPUT_CATCHMENT_RATIO`, `OUTPUT_IMPACTED_PIDS` | `domain.placement` | Built-in physical BMP design metadata shared by inventory and annual records. |
| `OUTPUT_TREATED`, `OUTPUT_REMOVED` | `science.bmp_response.records` | Keys for the in-memory treated and removed mass-rate arrays, formerly imported from `outputs.annual_records`. |
| Remaining `OUTPUT_*` fields, mass and ratio prefixes, `MASS_SUFFIX`, `DIR_SCENARIO_METRICS` | `outputs.annual_records` | Native annual BMP records and scenario summaries. |
| `XAXIS_*`, `YAXIS_*`, `DIR_OUTLET_TRAJECTORIES`, `FILE_ALL_SCENARIOS_PARQUET` | `outputs.annual_trajectories` | Axis IDs stored in the trajectory table and its published path. |

The GeoPackage registry and `required_input_tables` previously imported from
`config.schema` now live in `config.annual.geopackage_schema`. For
parameter-name lookups, import `parameter_unit_kind`, `physical_parameter_domain`,
`sampling_kind_for_parameter` and `validate_parameter_value` from
`science.annual.parameters`. The generic `physical_domain_for_sampling_kind`
and `validate_scalar_in_domain` functions belong to `common.parameter_bounds`.

For pollutant label normalization, replace
`common.utils.normalize_pollutant_label` with
`science.pollutants.normalize_pollutant_label`.

### Input tables, distributions and cost CSVs

Direct Python callers can use the following imports. All module paths are
relative to `basin_bmp_sim`.

| Previous module | Current module | Functions |
|---|---|---|
| `common.utils` | `common.table_normalization` | `is_nonblank`, `normalize_columns`, `concat_input_rows` |
| `common.utils` | `common.distributions` | `parse_percent_keys` |
| `common.utils` | `config.keys` | `ci_get` |
| `domain.statistics_validation` | `common.table_normalization` | `require_columns`, `validate_unique_rows` |
| `domain.statistics_validation` | `common.statistics_validation` | `validate_named_parameter_stats`, `validate_numeric_distribution_rows`, `validate_distribution_bounds`, and `validate_numeric_stats` (formerly `_validate_numeric_stats`) |
| `domain.statistics_validation` | `domain.practices` | `normalize_cps_column` |
| `domain.parameter_validation` | `common.parameter_bounds` | `validate_numeric_columns_in_domain` |
| `domain.statistics_validation`, `domain.parameter_validation` | `config.input_distributions` | `validate_stats_rows`, `validate_physical_distribution_rows` |
| `domain.cost_tables` | `bmp_generation.cost_tables` | `load_cost_table` |

The annual and standalone strategy loaders use the same cost CSV reader. It
normalizes the practice code before comparing rows across files. For example,
if one file contains CPS 340 and another has a trailing space after 340, two
otherwise identical seed-cost rows count once. Different prices for the same
practice and component raise a validation error. Distinct components such as
seed and labor still add together in file order.

### Parcel inputs and host selection

Custom Python code that imports parcel functions can use these paths relative
to `basin_bmp_sim`.

| Previous import | Current import |
|---|---|
| `common.landscape_geometry` | `config.parcel_geometry` for `read_domain`, `read_parcel_layer`, `prepare_parcel_geometry`, `ensure_metric_crs` and `reproject_geometry` |
| `domain.parcel._sample_parcel_index` | `bmp_generation.selection.sample_parcel_index` |

The on-disk drainage table still records the immediate downstream parcel in
`pid_down`. Both generation and annual science use
`domain.parcel_graph.immediate_upstream_indices` to index those links across
the full modeled landscape, including parcels ineligible for BMP placement.

### Native run directories

Python scripts that imported `validate_native_output`, `reserve_native_output`
or `finish_native_output` from `basin_bmp_sim.execution.output_safety` can now
import them from `basin_bmp_sim.outputs.native_annual`. The native runner uses
these functions to reserve a fresh output directory and record completion
after the scenario files and ensemble trajectories have been written.

### Physical practice definitions

Import `PracticeDefinition` (formerly in `bmp.practice_definition`) and
`PRACTICES`, `resolve_practice` or `design_family` (formerly in
`bmp.practice_registry`) from `domain.practices`. Scripts that imported
`PRACTICE` from a practice-specific module can request the same definition by
CPS code. For example, `resolve_practice(657)` returns the wetland restoration
definition with its wetland design family. Use `domain.practices.practice_report_name`
for the labels written to annual records. CPS 657 retains its historical
output label `CPS 657`.

| Previous module, relative to `basin_bmp_sim.bmp` | CPS code for `resolve_practice` |
|---|---|
| `infield.no_till_329` | 329 |
| `infield.cover_crop_340` | 340 |
| `grassed_waterway.grassed_waterway_412` | 412 |
| `infield.nutrient_management_590` | 590 |
| `wetland.constructed_wetland_656` | 656 |
| `wetland.wetland_restoration_657` | 657 |

### Bundled BMP response methods

Both annual formulations resolve practice effects through
`basin_bmp_sim.science.bmp_response.registry.resolve_response_method`. For
example, a grassed waterway still uses the family `grassed` and method ID
`plet_pathway_efficiency`. Existing formulation YAML and replay records use the
same values. Scripts that import these implementation modules directly can
update their import paths using the table below.

| Former module under `basin_bmp_sim.bmp` | Current module under `basin_bmp_sim.science.bmp_response` |
|---|---|
| `response_method_registry` | `registry` |
| `pathways.plet_pathway_efficiency` | `pathway_efficiency` |
| `infield.response.plet_pathway_efficiency` | `infield` |
| `grassed_waterway.response.plet_pathway_efficiency` | `grassed_waterway` |
| `wetland.response.plet_pathway_efficiency` | `wetland` |

Direct calls to the private `_simulate_grassed` and `_simulate_wetland`
functions now require `design=...`. Pass the physical `BMPDesign` for the
placement. When generating a design in a custom native workflow, call
`bmp_generation.designs.sample_bmp_design(ctx, parcel_idx, cps)` before
applying the response. The wetland kernel reads the affected parcels and
fractions from that design. Both supported annual workflows already supply it.

## Integrating another scientific model

A configured factory receives `(parameters, input_files)` and returns a
callable `evaluator(inventory, rng)` with `metric_specs`. The evaluator owns
translation to model inputs, model execution and extraction of declared
outputs. The framework does not require `initialize/update/finalize`, a clock,
grids, variable getters/setters or a BMI wrapper. A resource-owning evaluator
can provide `close()`; individual BMP attribution additionally requires
`evaluate_with_impacts()` and reconciled ordered contributions.

An existing external annual backend needs an explicit integration implementing
this whole-inventory contract. Renaming its former `apply_bmp` or `snapshot`
methods is not sufficient. Models still need to support the selected practices,
physical dimensions, spatial mappings and response metrics scientifically.
See [model integration](model_integration.md) and
[the evaluator contract](inventory_evaluation.md).

## Retired commands and checkpoints

The native annual YAML command remains available:

```bash
basin-bmp-sim examples/east_fork/statistical/deterministic/formulation.yaml --outputs outputs/native_statistical --seed 42
```

It executes the bundled annual realization directly and retains its detailed
native diagnostics and replay outputs. It is separate from expanding a study's
strategies and uncertainty experiment. See
[annual execution](bundled_models/annual_execution.md).

The former selected-backend execution options are retired:
`--backend-selection`, `--coupled-result`, `--analysis-config`,
`--analysis-result`, `--input-trace-result`, `--input-ledger-result` and
`--confirm-external-independent-draws` on `basin-bmp-sim`. They produce an
explicit migration error. Startup/selection JSON files, external annual BMI
bundles, BMI exchange contracts and selected-backend checkpoints no longer
select an execution path. Old selected-backend checkpoints cannot be resumed
through the study or native runner.

### Analyzing existing annual result-v2 files

Completed historical annual ensemble JSON can still be analyzed without its
retired producer. These commands now live under `analysis.annual`:

```bash
python -m basin_bmp_sim.analysis.annual.ensemble_analysis existing_ensemble.json decision_support.json analysis.json
python -m basin_bmp_sim.analysis.annual.ensemble_comparison comparison_sources.json decision_support.json comparison.json
python -m basin_bmp_sim.analysis.annual.strategy_uncertainty comparison_sources.json decision_support.json uncertainty_settings.json uncertainty.json
python -m basin_bmp_sim.analysis.annual.realization_trace existing_ensemble.json input_trace.json --ledger input_ledger.json
python -m basin_bmp_sim.analysis.annual.input_sensitivity existing_ensemble.json input_trace.json decision_support.json sensitivity_settings.json sensitivity.json
```

The filenames above represent the corresponding existing result/configuration
files. These are offline analysis commands, not a new result-v2 simulator.
External result tracing retains its explicit confirmation requirement where
applicable; see [annual input sensitivity](bundled_models/ensemble_analysis.md#realization-aligned-sensitivity)
and [annual ensemble analysis](bundled_models/ensemble_analysis.md).
Plot renderers remain together under `analysis.reporting`; scientific
persistence belongs under `outputs`.

## Replay compatibility and random sequences

The annual replay JSON schema remains version **1**. Existing fields such as
`scenario_id`, placement choices/designs, efficiencies, failure state, recovery
gains and cost retain their serialized names and meanings. Native filenames
such as `scenario_definitions/sN.json` are preserved. A replay still requires
the original formulation, inputs, seed and compatible execution settings;
it is not a complete scientific-state snapshot or a physical inventory.

The native route preserves 32-bit child-state seeds and one interleaved worker
RNG. Independent inventory/evaluation execution uses different seed domains,
and the independent annual evaluator uses named scientific streams. Historical
selected ensembles used a 64-bit child-seed schedule. Equal root seeds across
those paths do not imply identical realizations.

`outputs.annual_ensemble.export_ensemble_replays(result_file, output_dir)` remains
a Python helper for extracting saved records from a historical ensemble. There
is no replacement `-m` exporter CLI. Extracted historical uint64-seeded records
must not be presumed compatible with the native YAML runner's uint32 seed
schedule or a different scientific provider. Preserve the original scientific
and seed assumptions when interpreting them.

## Verification evidence must be regenerated

Acceptance, portability and release-gate evidence now use schema version **5**
and describe the callable evaluator and primary study workflow. Historical
version-4 evidence exercised the removed interface and cannot qualify for the
new gate. Keep it as a historical record and collect fresh evidence in a new
directory; changing its version, scope, platform or hashes is not verification.

The current checks cover evaluator repeatability/state reset, optional cleanup,
actual serial-versus-spawned study results, a completed checkpoint resume and
report generation without altering completed run files. Genuine Windows and
Linux evidence is collected separately. They establish software behavior for
the declared workload, not empirical scientific validity or support for every
possible model. See [developer verification](release_verification.md) and
[the detailed evidence contract](release_evidence.md).

Tests whose only purpose was the removed BMI packet, grid, clock, adapter or
selected-backend protocol are retired. Their absence is not treated as proof
of equivalent scientific behavior. Direct annual coordinator tests cover
state isolation, native draw sequencing, output accounting, failure handling,
domain checks and replay. Existing scientific goldens, mass/AFO/pathway tests,
independent-evaluation tests and version-1 replay fixtures remain. New study
verification tests cover the maintained execution boundary.

The standard regression suite is `python -m pytest tests`. Shipped-example
documentation checks remain separately opt-in:

```bash
python -m pytest scripts/test_documentation.py
```

## Preparing annual inputs in Python

Scripts that called `config.loading.load_and_validate_all` can update their
import. The native runner uses the default `include_strategy=True`. For an
inventory whose placements and costs have already been generated, load the
scientific inputs as follows.

```python
from basin_bmp_sim.config.annual.inputs import load_and_validate_all

data = load_and_validate_all(cfg, logger, include_strategy=False)
```

Other direct loader imports moved as follows. Paths are relative to
`basin_bmp_sim.config`.

| Previous module | Current module | Inputs |
|---|---|---|
| `plet_loading`, `plet_tables` | `annual.plet_rusle` | PLET/RUSLE parameters, hydrology, concentrations and optional defaults. The three PLET-specific table assembly functions formerly in `table_sources` also live here. |
| `statistical_loading` | `annual.statistical` | Statistical pollutant loads and aggregate pathway fractions. |
| `bmp_loading` | `annual.bmp_response` | Scientific efficiency tables and pathway coverage. |
| `bmp_loading` | `annual.strategy` | `load_bmp_selection_probabilities` and `_load_bmp_cost` for native placement. |
| `spatial_loading` | `annual.spatial` | Domain, parcel and outlet geometry, parcel routing and outlet membership. |
| `spatial_loading` | `annual.delivery` | Delivery ratios and optional outlet statistics. `load_outlet_statistics(cfg, logger)` returns the target and mean tables in that order. Either may be `None`. |
| `spatial_loading` | `annual.strategy` | Parcel selection weights for native placement. |
| `scopes` | `annual.scopes` | Spatial input overrides and HUC assignment, including `assign_parcels_to_hucs`. |
| `table_sources` | `annual.tables`, `annual.geopackage_schema` | Table I/O and normalization live in `annual.tables`. GeoPackage schema checks live with the schema declaration. |

Scripts that normalize annual YAML or call individual validators can use the
following imports. The module names are relative to `basin_bmp_sim.config`.

| Previous module | Current module | Functions |
|---|---|---|
| `settings`, `validation.configuration` | `annual.settings` | `apply_config_defaults`, `normalize_config`, `resolve_config_paths`, `scientific_config`, `validate_config` |
| `validation.plet` | `annual.plet_rusle_validation` | `validate_plet_input_table`, `validate_plet_runtime_inputs` |
| `validation.selection` | `annual.strategy` | `validate_bmp_selection_table` |
| `validation.statistical` | `annual.statistical` | `validate_statistical_load_rates` |
| `validation.statistical` | `annual.bmp_response` | `validate_statistical_efficiency_coverage` |
| `reporting` | `annual.validation_report` | `format_input_validation_report` |

For the two defaults previously imported from `config.settings`, import
`DEFAULT_BUFFER_DEPTH_FT` and `DEFAULT_BMP_FAIL_REDUCTION` from
`basin_bmp_sim.config.keys`.

Each annual load reads the source parcel–outlet relationships once and uses
them for scoped delivery defaults, the modeled network and delivery validation.
A parcel outside the modeled boundary can still appear in the source
relationships. The loader checks the source IDs before filtering the network
to modeled parcels. If the optional `model_input_schema` table is present,
its single `schema_version` value must equal 3. Fractional values such as
`3.5` were previously truncated and now raise a validation error.

The annual evaluator factory and study commands keep their existing call
signatures. Scripts constructing annual inputs directly can use
`PreparedAnnualInputs.from_loaded(cfg, data, logger)`. Pass that record to
`AnnualScientificContext` or `evaluate_annual_inventory` in place of the old
`_shared_payload()` dictionary.

For native execution, `AnnualEnsembleRunner(cfg, data, logger)` prepares both
records. Its `prepared.science` holds the full parcel domain and scientific
lookups. Its `prepared.placement` holds eligible host indices, ordered practice
probabilities and cost assumptions.

## Preparing animal feeding operation inputs in Python

The annual AFO loader reads the operation, animal, manure and hydrology tables.
Import it and the excretion reference reader from their input owner.

```python
from basin_bmp_sim.config.annual.afo import load_afo_inputs, reference_excretion_factors
```

Previous imports used `science.afo.inputs.load_afo_inputs` and
`science.afo.excretion.reference_excretion_factors`. For statistical AFO
inputs, iterating over the prepared `hydrology` mapping now follows the
modeled parcel table. A parcel-specific hydrology row takes precedence over
its HUC row, followed by the domain default.

`science.afo.excretion.animal_production` still calculates annual nutrient
production. Scripts that use `science.random_streams.animal_rows` can import
`animal_rows` from `science.afo.sampling`.

For scripts that call a manure baseline or inspect native nutrient budgets
directly, the following imports are relative to `basin_bmp_sim.science`.

| Previous import | Current import |
|---|---|
| `afo.feedlot.apply_afo_baseline` | `afo.concentration_increment.initialize_concentration_increment_baseline` |
| `afo.manure.mass_afo_realization` | `afo.mass_balance.initialize_mass_balance` |
| `afo.manure.manure_surface_export_kg` | `afo.mass_balance.manure_surface_export_kg` |
| `afo.allocation._select_manure_fields` | `afo.manure_allocation._select_manure_fields` |
| `afo.recovery.apply_afo_feedlot_manure_effect` | `afo.feedlot_recovery.apply_afo_feedlot_manure_effect` |
| `accounting.afo_accounting` | `accounting.afo` for `build_operation_budget_rows` and `build_load_component_rows` |

## Inspecting a scientific realization

For scripts that inspected `AnnualScientificContext`, read current pathway
loads from `model.response_state.pathway_load_rates`, where `model` is the
initialized `AnnualModelRealization`. Use `model.response_state.afo` for the
current feedlot and manure components, baseline copies and recovery records.
When invoking the bundled baseline, BMP response or AFO kernels directly, pass
the realization’s `response_state` as a keyword argument. The response method
also accepts `targets_feedlot=True` for a placement treating the feedlot source.
The evaluator factory, study commands and replay format keep their existing
interfaces.

## Work intentionally deferred

The refactor removes the execution machinery that was no longer needed while
preserving scientific equations, draw order and versioned outputs. It does not
claim that every scientific module has reached its final organization.

- The native annual coordinator is specific to the bundled formulations; it
  is not a generic scientific lifecycle or automatic adaptive BMP optimizer.
- Physical design families and model-specific scientific compatibility still
  constrain integrations; arbitrary physical/scientific plugins are not
  enabled merely by removing BMI.

See [source ownership](framework_architecture.md) for current boundaries and
[terminology](terminology.md) for the model, model structure, formulation and
parameterization distinctions retained throughout the documentation.
