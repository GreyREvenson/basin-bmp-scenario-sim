# Development, verification and migration

[README](../readme.md) | [Model integration](model_integration.md) | [Study execution](study_execution.md)

This guide describes source ownership, contributor checks, recorded release
evidence and migration from earlier internal APIs. Scientific formulations and
assumptions are documented in the [bundled model overview](bundled_models/model_overview.md).

## Source ownership

The framework passes validated physical inventories to a scientific evaluator,
then analyzes its declared responses. Model-specific translation, execution and
aggregation belong to the evaluator. Paths below are relative to `basin_bmp_sim`.

| Owner | Responsibility |
|---|---|
| `bmp_generation` | Physical strategies, eligibility, placement, designs and costs. `strategy.BMPStrategy` prepares inputs and generates inventories with fresh state. |
| `domain` | Inventory and landscape contracts, practice definitions, placement values and parcel connectivity. |
| `config` | Parse configurations, resolve assets and prepare inputs. `study.prepare_study` expands strategies and fingerprints a proposed run. |
| `contracts.evaluation` | Public evaluator protocol, metric declarations and response/attribution validation. |
| `execution.evaluation`, `execution.experiments` | Prepare evaluators, realize parameter sets, invoke scientific replicates and manage evaluator lifetimes. |
| `execution.study` | Run/resume strategies and coordinate reporting. |
| `execution.generate_inventory`, `evaluate_inventory`, `stream_inventory`, `stream_workers` | Generation, evaluation and streaming orchestration, including worker sessions and input checks. |
| `outputs` | Persist and verify inventories, evaluations, studies, streaming checkpoints and annual formats. `stream_store` commits each batch in one SQLite transaction. |
| `common` | Shared sampling, random streams, provenance, path safety and basic I/O. |
| `analysis` | Metric summaries, objective validation, target attainment, strategy comparisons and uncertainty analysis. |
| `analysis.reporting` | Figure renderers and plot indexes. |
| `analysis.annual` | Analysis of native and completed historical annual results. |
| `config.annual` | Load scientific annual inputs and native selection/cost inputs. `assets` discovers recognized nested scientific dependencies. |
| `science.formulations` | Formulation registry and process-method selection. |
| `science.annual`, `science.bmp_response` | Annual scientific state, inventory evaluation, efficiency/failure draws and practice effects. |
| Other `science` packages | Hydrology, sediment, AFO processes, routing and mass accounting. |
| `execution.annual` | Native annual placement, scientific-response and cost coordination. |
| `verification` | Evaluator acceptance, study portability and release evidence. |

General physical generation is independent of annual science. The framework
loads a scientific implementation when its evaluator is selected.
`reference_backend.inventory_demo` demonstrates the callable contract with an
illustrative calculation. Physical design families remain explicit, and each
integration must validate supported practices, dimensions and spatial mappings.

## Execution contract and state

A configured `factory(parameters, input_files)` returns a callable
`evaluator(inventory, rng)` declaring `metric_specs`. These specify metric names,
units, locations, spatial/temporal support and paired-baseline availability.
Optional `evaluate_with_impacts(inventory, rng)` supplies ordered contributions that reconcile
with the aggregate change. See [model integration](model_integration.md) for
complete schemas and integration examples.

A prepared evaluator is reused per parameter set, or per parameter set within
each streaming worker. It must reset scientific state for every call. Each
invocation receives an isolated inventory copy. The framework calls optional
`close()` after success or a subsequent failure. A factory that fails before
returning owns cleanup of its partial allocation.

Physical and economic random streams are separate. Scientific evaluation has
its own seed domain, keyed additionally by parameter set and replicate for
controlled experiments. Standalone generation and decoupled evaluation are
serial and persist inventories and evaluations separately. Streaming uses bounded batches, ordered reduction and
coordinated retention/checkpoint updates, and publishes completion after worker
cleanup. See [study execution](study_execution.md).

Each study uses one evaluation definition. Formulation comparisons reuse
retained inventories in separate evaluation runs or use separate studies.

For the bundled annual evaluator, `input_files.model_config` identifies the
formulation YAML. Its canonical factory is
`basin_bmp_sim.science.annual.evaluator:create_evaluator`. Known nested assets
are discovered without executing the factory. Other integrations declare all
scientific files/directories in `input_files`.

The native `AnnualRunCoordinator` directly joins `AnnualPlacementGenerator`
and `AnnualModelRealization`. Each realization owns mutable pathway and AFO
state. Native selection follows configured weights and eligibility, stopping
on count, cost or exhausted eligibility. Its historical interleaved random
sequence is described under [replay compatibility](#replay-compatibility-and-random-sequences).

## Contributor checks

Install the scientific, plotting and test dependencies and run the regression
suite from the repository root.

```bash
python -m pip install -e ".[native,dev]"
python -m pytest tests
python scripts/check_docstrings.py
```

Every maintained Python module and named function needs a NumPy-style
docstring, including private and nested helpers, methods, scripts and tests.
Use a concise purpose statement, document arguments under `Parameters`, and
describe returned or yielded values under `Returns` or `Yields`. Record units,
array dimensions, side effects and raised exceptions where they are part of
the contract. Methods can omit `self` and `cls`; standalone functions should
document explicit context arguments.

The documentation check parses source without importing it. It checks coverage,
parameter names against signatures, and the structure of parameter/result
entries; reviewers still need to verify scientific meaning and prose accuracy.
It also runs through `tests/test_docstring_coverage.py`. To check a subset, use
`python scripts/check_docstrings.py src/basin_bmp_sim/science`.

For changes confined to the model-independent workflow, a lighter environment
supports these focused checks.

```bash
python -m pip install -e ".[dev,reporting]"
python -m pytest tests/test_standalone_generation.py tests/test_inventory_evaluation.py tests/test_study.py tests/test_model_independent_core.py
```

With `.[native,dev]`, check shipped documentation/examples and water-quality
integration explicitly.

```bash
python -m pytest scripts/test_documentation.py
python -m pytest scripts/test_water_quality_integration.py
```

A specific annual parameterization can be checked with the single-realization
test. Set `BASIN_BMP_PORTABILITY_STUDY` to a streaming study YAML before invoking
the two-worker configuration test. A skipped test leaves that study unverified.

```bash
python -m pytest tests_cfg/test_user_config_integration.py --model-config examples/east_fork/plet_rusle/deterministic/formulation.yaml
python -m pytest tests_cfg/test_study_spawn_integration.py
```

Changes to predictions also need review of scientific assumptions, units and
calibration. For scaling measurements, fix the workload, retention and batch
size while varying workers. Record total evaluations, formulation, environment,
elapsed time, peak memory including workers, SQLite size and total output size.

## Package verification

Build a wheel from the repository root.

```bash
python -m pip wheel --no-deps -w dist .
```

Install it in a fresh environment outside the checkout, using its actual path.

```bash
python -m pip install "/path/to/dist/basin_bmp_sim-0.1.0-py3-none-any.whl[reporting]"
python -m pip check
python -m pip show -f basin-bmp-sim
```

Confirm the package includes `reference_backend/inventory_demo.py`,
`basin_bmp_sim/data/afo/manure_excretion_reference.csv` and the license. Copy
`examples/independent` into a fresh working directory at that relative path
and run the installed commands there.

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent
basin-bmp-report outputs/independent
```

Inspect `study_manifest.json` and `report/report_manifest.json` for completion.
The manually triggered [dependency workflow](../.github/workflows/dependency-verification.yml)
runs regression/documentation checks and installed core-wheel workflows on
Linux and Windows.

## Release evidence

Recorded evidence covers a declared workload's software behavior. Empirical
calibration and scientific validity require separate evaluation.

### Collect platform evidence

Run this command on actual Windows and Linux hosts with matching source,
evaluator and study inputs. It requires `.[dev,reporting]` for the independent
example and the selected model's dependencies for other evaluators.

```bash
python -m basin_bmp_sim.verification.local_verification examples/independent/study.yaml evidence --workers 2
```

The collector writes `acceptance.json` and the host's `windows.json` or
`linux.json`. One host returns `pending_evidence`. It runs every configured
strategy and removes temporary simulation/report outputs afterward.

Acceptance probes each strategy/parameter set with the first two selected
inventories and replicate 1. It validates five evaluations, including
same-instance repetition after another inventory, fresh-instance repetition
and inventory isolation. It closes three prepared lifetimes, including an
injected caller-failure case. Optional cleanup checks observe hook invocation
and return.

Portability compares serial and spawned runs, resumes a completed checkpoint
and generates a report. Use a streaming study with at least two selected
inventories per strategy, `batch_size >= 2` and 2–64 workers. The independent
example has 12 inventories, three parameter sets and four replicates, giving
144 evaluations per complete run and 15 separate acceptance evaluations.
For expensive formulations, explicitly configure a smaller verification study.

The checks can also run separately. Acceptance accepts a decoupled study.
Use the actual platform's filename for portability.

```bash
python -m basin_bmp_sim.verification.acceptance examples/independent/study.yaml evidence/acceptance.json
python -m basin_bmp_sim.verification.portability examples/independent/study.yaml evidence/linux.json --workers 2
```

Python APIs are `acceptance.accept_study(study_path)`,
`portability.verify_portability(study_path, workers=2)` and
`local_verification.run_local_verification(study_path, evidence_dir, workers=2)`
under `basin_bmp_sim.verification`. Put process-spawning calls inside an
`if __name__ == "__main__":` guard in an importable script.

### Combine platform reports

Copy the opposite host's report into the evidence directory, or combine
separately collected reports. The collector rejects stale or incompatible
existing opposite-platform evidence before replacing local reports.

```bash
python -m basin_bmp_sim.verification.release_gate --acceptance evidence/acceptance.json --windows evidence/windows.json --linux evidence/linux.json --report evidence/readiness.json --require-ready
```

A complete review returns `ready_for_architecture_release_review`. Missing
reports produce `pending_evidence`, which exits nonzero with `--require-ready`.
Malformed/inconsistent evidence raises an error and preserves any previous
review file. The gate also audits the illustrative evaluator's static imports
against the public evaluation contract.

Reports are unsigned local JSON, so reviewers must corroborate their origins
and actual platform runs. The host is recorded automatically. New reports are
published atomically per file, after validation. An OS failure between files
can leave a partial bundle that needs another gate review.

### Identities and evidence schemas

All three report schemas are version **5**.

| Report | Version field | Required scope |
|---|---|---|
| Acceptance | `acceptance_schema_version` | `inventory_evaluator_repeatability_and_lifetime_verification` |
| Portability | `portability_schema_version` | `study_serial_spawn_completed_resume_and_reporting_verification` |
| Gate | `release_gate_schema_version` | No `scope` field. Reviews matching acceptance and Windows/Linux reports. |

Acceptance and portability each record five SHA-256 identities.

| Field | Identified content |
|---|---|
| `configuration_sha256` | Study, evaluation and file-backed strategy YAML. Inline strategies are part of the study text. |
| `scientific_inputs_sha256` | Declared scientific and landscape assets, directory members and recognized sidecars. |
| `evaluation_contract_sha256` | Inventory, metric/result and evaluator execution contract source. |
| `framework_source_sha256` | Framework Python source and bundled JSON/CSV data. |
| `evaluator_source_sha256` | Selected factory's entrypoint file. |

Configuration and source text normalize CRLF to LF. Scientific assets require
identical bytes, including relative member names for directories. Absolute
checkout/output locations are excluded, but absolute paths written in YAML
remain configuration content. Collection rechecks identities after execution.
The gate requires matching identities and checks current installed framework,
contract and evaluator-entrypoint source. Runtime versions are recorded.
Transitive evaluator modules, native libraries and undeclared assets require
separate environment documentation.

Serial/spawn comparisons are exact within each host and cover scientific
summaries and every retained record. Summary retention omits individual-record
comparisons. Windows and Linux each compare against their own serial run.
Resume evidence concerns an already completed checkpoint. Interrupted batches
and abrupt worker failures have separate regression tests. Reporting checks
completion, referenced figure files and preservation of run files.

Regenerate obsolete evidence with current source in a new directory. Version-4
reports exercised a retired interface and cannot qualify for the current gate.

## Migration and compatibility

Reinstall after source updates using the contributor command above. The
primary commands remain `basin-bmp-run` and `basin-bmp-report`. Distribution
and import names remain `basin-bmp-sim` and `basin_bmp_sim`.

Source paths/content contribute to execution fingerprints. Finish a partial
run in its original environment or start a new output directory. Preserve
recorded hashes. Compatible completed outputs remain readable/reportable
through manifest verification. The study/evaluation/strategy organization and
existing versioned field names remain intact.

The `implementation` and `interfaces` packages have been removed without
forwarding modules. Update the annual evaluator factory to the canonical path
shown above. External annual backends need a whole-inventory integration
with `metric_specs`. See [model integration](model_integration.md).

### Internal Python imports

All paths in this table are relative to `basin_bmp_sim`.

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
| `implementation.coupled_replay.CoupledPlacementRecord` | `outputs.annual_replay.PlacementReplayRecord` for completed records. `science.bmp_response.records.BMPResponseInputs` for scientific requests |
| `science.model_context.ScenarioModelContext` | `science.annual.context.AnnualScientificContext` |
| `science.prepared_inputs.PreparedModelInputs` | `science.annual.inputs.PreparedAnnualInputs` |
| `science.formulations.annual_realization` | `science.annual.realization` |
| `interfaces.inventory_evaluation` | `contracts.evaluation` for declarations/validation. `execution.evaluation` for invocation/lifecycle |
| `interfaces.annual_inventory_evaluator:create_evaluator` | `science.annual.evaluator:create_evaluator` |
| `interfaces.uncertainty` | `config.experiments`, `execution.experiments` and `common.random_streams`, according to responsibility |
| `execution.input_provenance` | `common.provenance`, `config.evaluation` and `config.annual.assets`, according to responsibility |
| `execution.monte_carlo_driver.Model` | `execution.annual.runner.AnnualEnsembleRunner` |
| Top-level `reporting` modules | `analysis.reporting` renderers, `analysis.annual.bmp_summaries` numerical summaries and `outputs.annual_trajectories` persistence |
| Top-level `certification` modules | `verification` modules and verification-named functions |

### Decision-analysis Python imports

Import `parse_targets` and `validate_objective` from
`basin_bmp_sim.analysis.objectives`, passing the evaluation metric declarations.
The following paths are relative to `basin_bmp_sim.analysis`.

| Previous module | Current module | Examples |
|---|---|---|
| `inventory_summary` | `evaluation_summaries` | `summarize_evaluations`, `summarize_metric_values` |
| `inventory_decisions` | `decision_support` | `implementation_summary`, `decision_summary` |
| `trajectories` | `attributed_trajectories` | `trajectory`, `parse_trajectory` |
| `response_grids` | `attributed_response_grids` | `parse_grids`, `report` |
| `uncertainty_experiment` | `experiment_analysis` | `summarize_experiment`, `compare_matched_evaluations` |

YAML and persisted reports retain the fields `trajectories` and `response_grids`.
Attribution describes contributions to the completed inventory in its declared
order. See [ensemble analysis](ensemble_analysis.md).

### PLET/RUSLE Python imports

The first table maps modules under `basin_bmp_sim.science` to modules under
`science.formulations.plet_rusle`. The second uses `science` for both columns.

| Previous module | Current module | Symbols |
|---|---|---|
| `plet_classification`, `plet_defaults`, `plet_rows` | `parameters` | Classification, scientific defaults and parcel overrides retain their function names. |
| `plet_sampling` | `sampling` | Parcel parameters, hydrology and concentration samplers. |
| `plet_initialization`, `formulations.plet_rusle` | `baseline` | `initialize_plet_rusle_state`, `initialize_plet_rusle_baseline`. |
| `plet_state` | `state` | `LoadState` is now `PletRusleState`. |
| `nutrients.surface_load_plet_emc` | `pathway_loads` | `calculate_plet_pathway_load_rates`. |
| `nutrients.surface_load_plet_emc` | `diagnostics` | `calculate_load_diagnostics`. |
| `diagnostics.load_parameter_records` | `diagnostics` | `model_parameter_records` is now `build_parameter_diagnostics`. |

| Previous module | Current module | What to import |
|---|---|---|
| `process_method_registry` | `formulations.methods` | `resolve_process_method`, `resolve_plet_process_methods`, `ProcessImplementation` and `PletProcessMethods` |
| `hydrology.runoff_plet_curve_number` | `hydrology.plet_runoff` | `plet_annual_surface_runoff_in` and the two public runoff-depth helpers |
| `hydrology.infiltration_plet_balance` | `hydrology.plet_infiltration` | `plet_annual_infiltration_in` |
| `sediment.soil_loss_rusle` | `sediment.rusle_delivery` | `rusle_sediment_load_rate_kg_ha_yr` |

Formulation IDs remain `plet_rusle_annual_v1` and `statistical_annual_v1`.
Process IDs remain `plet_curve_number`, `plet_balance`, `rusle`, `plet_emc`
and `statistical_pathway_loads`.

### Imports from the former constants module

Replace `basin_bmp_sim.domain.constants` imports with the owners below.
Paths are relative to `basin_bmp_sim`.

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

`config.schema.required_input_tables` and its GeoPackage registry moved to
`config.annual.geopackage_schema`. Parameter-name helpers
`parameter_unit_kind`, `physical_parameter_domain`, `sampling_kind_for_parameter`
and `validate_parameter_value` belong to `science.annual.parameters`.
Generic `physical_domain_for_sampling_kind` and `validate_scalar_in_domain`
belong to `common.parameter_bounds`. Pollutant normalization moved from
`common.utils` to `science.pollutants`.

### Input tables, distributions and cost CSVs

Paths are relative to `basin_bmp_sim`.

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

The shared cost reader normalizes practice codes, collapses identical rows
across files and rejects conflicting prices for the same practice/component.
Distinct cost components add together in file order.

### Parcel inputs and host selection

| Previous import | Current import |
|---|---|
| `common.landscape_geometry` | `config.parcel_geometry` for `read_domain`, `read_parcel_layer`, `prepare_parcel_geometry`, `ensure_metric_crs` and `reproject_geometry` |
| `domain.parcel._sample_parcel_index` | `bmp_generation.selection.sample_parcel_index` |

`pid_down` remains the immediate downstream parcel. Both workflows use
`domain.parcel_graph.immediate_upstream_indices` across the full modeled
landscape, including parcels ineligible for BMP placement.

`validate_native_output`, `reserve_native_output` and `finish_native_output`
moved from `execution.output_safety` to `outputs.native_annual`.

### Physical practice definitions

Import `PracticeDefinition`, `PRACTICES`, `resolve_practice` and `design_family`
from `domain.practices`, replacing `bmp.practice_definition` and
`bmp.practice_registry`. Replace practice-specific `PRACTICE` imports using
the CPS code below. `practice_report_name` supplies annual record labels,
including the retained label `CPS 657`.

| Previous module, relative to `basin_bmp_sim.bmp` | CPS code for `resolve_practice` |
|---|---|
| `infield.no_till_329` | 329 |
| `infield.cover_crop_340` | 340 |
| `grassed_waterway.grassed_waterway_412` | 412 |
| `infield.nutrient_management_590` | 590 |
| `wetland.constructed_wetland_656` | 656 |
| `wetland.wetland_restoration_657` | 657 |

### Bundled BMP response methods

Resolve methods with `science.bmp_response.registry.resolve_response_method`.
Existing family/method IDs and replay values remain unchanged.

| Former module under `basin_bmp_sim.bmp` | Current module under `basin_bmp_sim.science.bmp_response` |
|---|---|
| `response_method_registry` | `registry` |
| `pathways.plet_pathway_efficiency` | `pathway_efficiency` |
| `infield.response.plet_pathway_efficiency` | `infield` |
| `grassed_waterway.response.plet_pathway_efficiency` | `grassed_waterway` |
| `wetland.response.plet_pathway_efficiency` | `wetland` |

Private `_simulate_grassed` and `_simulate_wetland` calls require `design=...`.
Pass the placement's `BMPDesign`, generated with
`bmp_generation.designs.sample_bmp_design(ctx, parcel_idx, cps)` when needed.
The wetland kernel uses its affected parcels and treatment fractions.

### Preparing annual inputs in Python

Replace `config.loading.load_and_validate_all` with the annual input loader.
Use `include_strategy=False` when physical placements and costs already exist.
The native runner retains the default `True`.

```python
from basin_bmp_sim.config.annual.inputs import load_and_validate_all

data = load_and_validate_all(cfg, logger, include_strategy=False)
```

Both tables below use paths relative to `basin_bmp_sim.config`.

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

| Previous module | Current module | Functions |
|---|---|---|
| `settings`, `validation.configuration` | `annual.settings` | `apply_config_defaults`, `normalize_config`, `resolve_config_paths`, `scientific_config`, `validate_config` |
| `validation.plet` | `annual.plet_rusle_validation` | `validate_plet_input_table`, `validate_plet_runtime_inputs` |
| `validation.selection` | `annual.strategy` | `validate_bmp_selection_table` |
| `validation.statistical` | `annual.statistical` | `validate_statistical_load_rates` |
| `validation.statistical` | `annual.bmp_response` | `validate_statistical_efficiency_coverage` |
| `reporting` | `annual.validation_report` | `format_input_validation_report` |

The two defaults `DEFAULT_BUFFER_DEPTH_FT` and `DEFAULT_BMP_FAIL_REDUCTION`
belong to `config.keys`. The loader checks parcel–outlet source IDs before
filtering to the modeled network. If `model_input_schema` exists, its single
`schema_version` must equal integer 3.

Construct `PreparedAnnualInputs.from_loaded(cfg, data, logger)` for
`AnnualScientificContext` or `evaluate_annual_inventory`, replacing
`_shared_payload()`. `AnnualEnsembleRunner(cfg, data, logger)` prepares
`prepared.science` for the full domain/scientific inputs and
`prepared.placement` for eligible hosts, ordered practice probabilities and costs.

### Preparing animal feeding operation inputs in Python

Import `load_afo_inputs` and `reference_excretion_factors` from
`config.annual.afo`, replacing their `science.afo.inputs` and
`science.afo.excretion` locations. `animal_production` remains in
`science.afo.excretion`. `animal_rows` moved from `science.random_streams`
to `science.afo.sampling`. Statistical AFO hydrology follows modeled parcel
order, with parcel, HUC and domain precedence.

Paths below are relative to `basin_bmp_sim.science`.

| Previous import | Current import |
|---|---|
| `afo.feedlot.apply_afo_baseline` | `afo.concentration_increment.initialize_concentration_increment_baseline` |
| `afo.manure.mass_afo_realization` | `afo.mass_balance.initialize_mass_balance` |
| `afo.manure.manure_surface_export_kg` | `afo.mass_balance.manure_surface_export_kg` |
| `afo.allocation._select_manure_fields` | `afo.manure_allocation._select_manure_fields` |
| `afo.recovery.apply_afo_feedlot_manure_effect` | `afo.feedlot_recovery.apply_afo_feedlot_manure_effect` |
| `accounting.afo_accounting` | `accounting.afo` for `build_operation_budget_rows` and `build_load_component_rows` |

### Inspecting a scientific realization

For an initialized `AnnualModelRealization`, inspect
`model.response_state.pathway_load_rates` and `model.response_state.afo`.
Pass `response_state` as a keyword when directly invoking baseline,
BMP-response or AFO kernels. Response methods accept `targets_feedlot=True`
for placements treating feedlot sources.

### Retired commands and checkpoints

`basin-bmp-sim` remains the native annual YAML command, with diagnostic and
replay outputs described in [annual execution](bundled_models/annual_execution.md).
Its former selected-backend options now raise migration errors.

- `--backend-selection`, `--coupled-result`
- `--analysis-config`, `--analysis-result`
- `--input-trace-result`, `--input-ledger-result`
- `--confirm-external-independent-draws`

Startup/selection JSON, external annual BMI bundles and selected-backend
checkpoints no longer select a maintained execution path. Their partial runs
cannot resume through the study or native runner.

### Analyzing existing annual result-v2 files

Completed historical annual results remain readable through `analysis.annual`.
The filenames here represent existing result/configuration files.

```bash
python -m basin_bmp_sim.analysis.annual.ensemble_analysis existing_ensemble.json decision_support.json analysis.json
python -m basin_bmp_sim.analysis.annual.ensemble_comparison comparison_sources.json decision_support.json comparison.json
python -m basin_bmp_sim.analysis.annual.strategy_uncertainty comparison_sources.json decision_support.json uncertainty_settings.json uncertainty.json
python -m basin_bmp_sim.analysis.annual.realization_trace existing_ensemble.json input_trace.json --ledger input_ledger.json
python -m basin_bmp_sim.analysis.annual.input_sensitivity existing_ensemble.json input_trace.json decision_support.json sensitivity_settings.json sensitivity.json
```

External tracing retains its explicit confirmation requirement where applicable.
See [annual ensemble analysis](bundled_models/ensemble_analysis.md).

### Replay compatibility and random sequences

Annual replay remains schema **1**, including `scenario_id`, placement/design
choices, efficiencies, failures, recovery gains and costs. Native filenames
such as `scenario_definitions/sN.json` remain unchanged. Replay requires the
original inputs, formulation, seed and compatible execution settings.

`BMPResponseInputs` describes a pending scientific operation without cost.
`PlacementReplayRecord` and `AnnualReplayRecord` retain completed choices and
scientific draws. The native coordinator adds sampled cost to its output record.
Physical inventories retain implementations for repeated evaluation.

The native runner uses 32-bit child-state seeds and one interleaved worker RNG.
Independent workflows separate physical/scientific seeds, with named scientific
streams in the annual evaluator. Historical selected ensembles used 64-bit
child seeds. Equal root seeds across these paths need not reproduce realizations.

`outputs.annual_ensemble.export_ensemble_replays(result_file, output_dir)`
extracts historical replay records as a Python API. It has no replacement
`-m` exporter CLI. Preserve the original seed schedule and scientific provider
when interpreting extracted records.
