# Bundled model configuration, inputs and outputs

[Repository overview](../../readme.md) | [Formulations and equations](model_overview.md)

This reference describes the scientific inputs shared by the bundled annual
evaluator and native annual runner. Native scenario-selection and output
settings apply to the runner. Fixed-inventory studies supply placement decisions
through their physical strategy and use the framework's
[study outputs](../study_execution.md).

## Configuration

The example uses placeholder paths. The [East Fork examples](../../examples/east_fork/readme.md)
provide complete configurations.

```yaml
domain: ../domain/domain.gpkg
parcels: ../parcels/parcels.gpkg
outlets: ../outlets/outlets.gpkg
huc_parameters: ../hucs/hucs.gpkg        # optional
pollutants: [TN, TP, TSS]
cps: [340, 329, 590, 412, 656]
bmp_efficiency: ../bmps/bmp_efficiency.csv
bmp_cost: ../bmps/bmp_cost.csv           # optional
load_generation:
  mode: statistical                   # or plet_rusle
outputs: ../../outputs/run_1
random_seed: 42
n_scenarios: 100
bmp_limit_n: 50
deterministic_parcel_order: false
deterministic_bmp_type_order: false
deterministic_bmp_design_parameters: false
```

Relative paths resolve from the YAML file. GeoPackages may be renamed by
updating those paths, while internal table names remain schema names. Exact
duplicate YAML mapping keys are rejected, including duplicates introduced by
merge keys. Native case-insensitive fields also reject case-insensitive
collisions. Arbitrary generic parameter identifiers remain case-sensitive.

The optional `simulation.formulation` defaults to `statistical_annual_v1` or
`plet_rusle_annual_v1` according to load-generation mode. Explicit selections
must agree with that mode. `simulation.bmp_methods` can select the approved
`plet_pathway_efficiency` method for `wetland`, `grassed` and `infield` families.
Unknown formulations or incompatible methods fail validation. New scientific
models use the [callable evaluator interface](../model_integration.md).

Native parallel settings are optional. Inputs are resolved and loaded before
workers start.

```yaml
parallel:
  n_jobs: -1
  max_nbytes: "1M"
  temp_folder: /tmp/bmp-loky
```

### Native BMP eligibility and selection

The native runner samples parcels from `input_selection_weight`, a fixed-value
table of finite nonnegative weights. A NULL-pid row may provide a default.
Absent the table, weights are uniform. BMPs can be placed only on parcels in
the prepared selection table. Other parcels still participate in load
accounting and wetland connectivity.

A CPS can occur at most once per parcel. Feedlot-specific CPS codes require an
AFO host parcel. Other configured practices have no additional land-use or
physical-suitability filter. Stochastic sampling renormalizes parcel weights
over parcels with selectable BMPs, then BMP weights over eligible CPS codes
for the chosen parcel. Zero-weight options cannot be sampled. Exhausted
parcels consume no selection draws, and the loop ends when no selectable
placement remains.

Explicit `bmp_sel` CSV weights take precedence over cost-based or equal weights.
They are validated before worker sampling, preserving file order for choice
indexing. Direct Python callers with preloaded data must include
`bmp_selection_table` when `bmp_sel` is configured.

`deterministic_parcel_order: true` cycles through ascending eligible PIDs.
`deterministic_bmp_type_order: true` cycles through ascending CPS codes, skipping
already applied or ineligible practices. Each flag works independently and its
deterministic choice ignores probability weights.

`deterministic_bmp_design_parameters: true` uses a wetland area of 20% of its
host parcel with a 4:1 catchment-to-wetland ratio, and a grassed-waterway length
of 25% of parcel perimeter with 25% of parcel area treated. Other scientific
inputs and selection choices retain their configured uncertainty. Count/cost
stopping rules, geometry and failure are described in [BMP simulation](bmp_simulation.md).

### Optional AFO inputs

```yaml
animal_operations: animal_operations.gpkg
manure_loading:
  method: mass_based
  runoff_adjusted_export: false
  # excretion_factors: ../afo/custom_excretion.csv
  # reference_runoff_mm: 100  # required positive value if adjustment is enabled
```

A custom excretion CSV replaces the bundled reference. It contains long-form
`species, parameter, value/mean/sd/...` rows for TN/TP production in kg per
1,000 kg live animal mass per day and `representative_mass_kg` per species.
Animal-row overrides take precedence. Export fractions belong in
`afo_manure_management`. [AFO loading and inputs](animal_feeding_operations.md)
covers species, required tables, source assumptions and the alternative
PLET concentration-increment method.

## Spatial and structural tables

### Parcel GeoPackage

The `parcels` polygon/multipolygon layer requires unique integer
`pid INTEGER PRIMARY KEY`, which is also its feature identifier. A separate
`fid` parcel identifier is invalid. Parcel area and perimeter come from
geometry clipped to the domain. All `pid` and `pid_down` references are integers.

Two relationship tables are required, including an empty `parcel_down` when
there are no selected connections.

| Table | Natural key | Required relationship |
|---|---|---|
| `parcel_down` | `pid` | One immediate `pid_down` recipient per source, with both PIDs present in `parcels` |
| `parcel_outlets` | `pid, oid` | One row per modeled outlet receiving the parcel's load |

Terminal parcels have no `parcel_down` row. Multiple sources can share a
recipient, but self-links and directed cycles are invalid. The graph is reversed
in memory for upstream wetland traversal. The old `parcel_up` format is
unsupported. [Connectivity preparation](create_parcel_down.md) describes
representative whole-parcel routing and unresolved connections.

For each connection `p → q`, outlet memberships must satisfy
`outlets(q) ⊆ outlets(p)`. Include every modeled downstream monitoring outlet,
including nested gauges. The loader checks consistency after domain clipping
and reports offending PIDs/outlets. Terminals have no downstream membership
constraint.

Optional `model_input_schema(schema_version)` metadata identifies this layout
as version `3`. Unknown `input_*` tables fail validation. Structural tables
contain identity, geometry or relationships, with scientific variables in
separate attribute tables.

### Editing in QGIS

Schema-v3 non-spatial tables require a primary-key row identifier for editing,
usually technical `id INTEGER PRIMARY KEY`. The model ignores this technical
ID. For supported defaults, leave
`pid` NULL, never `*`. Delivery defaults require both `pid` and `oid` NULL.
Changing a parcel PID requires updating its relationships and inputs as a
coherent data migration.

### Domain and outlet GeoPackages

`domain:` provides one run-wide boundary, optionally multipart. Prefer the
spatial layer name `domain`. Its optional `input_*` tables omit a spatial key.
The outlet package requires a point layer `outlets` with unique `oid`.
Optional `outlet_stats` has natural key `oid, pollutant` and nonnegative
`target` and `mean` reference loads.

## HUC and domain parameter GeoPackages

Both load modes resolve each variable and natural key in this order.

```text
parcel-specific row > assigned-HUC row > domain row > NULL-pid parcel default
```

One optional package is selected by `huc_parameters`. Canonical HUC packages
have a `hucs` polygon layer with unique text `huc_id`, preserving leading
zeroes. Supported code lengths are 2, 4, 6, 8, 10, 12, 14 and 16 digits.
Optional `huc_level` must match that length. Each package must have one level,
valid non-overlapping polygons and a declared CRS. Existing `huc12` layers and
keys are also supported. The directory is never scanned for additional levels.

Use the same `input_*` table names and distribution columns at every scope.

| Variable tables | Parcel keys | HUC keys | Domain keys |
|---|---|---|---|
| PLET/RUSLE scalar parameters, selection weight | `pid` | `huc_id` | None |
| Statistical load rate | `pid, pollutant`, optional `pathway` | `huc_id, pollutant`, optional `pathway` | `pollutant`, optional `pathway` |
| Surface/subsurface concentrations | `pid, pollutant` | `huc_id, pollutant` | `pollutant` |
| Curve number/infiltration fraction | `land_cover, hsg`, optional `pid` | `huc_id, land_cover, hsg` | `land_cover, hsg` |
| Delivery ratios | `pid, oid` | `huc_id, oid` | `oid` |

HUC/domain RUSLE factors and concentrations may also use `land_cover` to select
the effective parcel class. HUC/domain delivery rows with NULL `oid` apply to
all connected outlets of inheriting parcels. Parcel lookup rows without `pid`
are defaults below HUC/domain rows, while exact PIDs supply local overrides.

The selected row supplies the entire fixed value or distribution. Missing
rows fall through, but malformed rows fail even when overridden. Required
coverage is checked after inheritance, so a required table can be absent from
the parcel package when other scopes cover it. Statistical aggregate and
pathway-specific rates cannot be mixed across scopes.

### Parcel-to-HUC assignment

Optional `parcel_huc(pid, huc_id, area_fraction)` assigns every modeled parcel
exactly once to a known HUC. Without it, the loader computes greatest-area
overlap using domain-clipped parcels, breaking ties by ascending HUC ID.
A parcel with no positive HUC overlap is an error. Values are never blended
across HUC boundaries. Stored `area_fraction` is optional, lies in [0, 1], and
is logged to `log.txt` without a console warning when below 0.75. Regenerate
stored assignments after changing either geometry layer.

```sh
python utils/create_parcel_huc.py parcels.gpkg hucs.gpkg
```

This utility updates only the registered `parcel_huc` table and supports
`--huc-layer`, `--huc-field` and `--parcel-layer`. It uses source geometry,
whereas automatic model assignment uses clipped geometry. HUC12 download and
workbook utilities are described in [PLET input preparation](model_overview.md#preparing-plet-inputs).

## Numeric input distributions

Each numeric row contains its own fixed value or distribution statistics.
This convention covers scientific inputs, efficiencies, costs and AFO
parameters. Supported columns include `value, mean, sd, min, p05, p10, p25,
p50, p75, p90, p95, max`, with table-specific identifiers and metadata such as
`sample_group`, `units` and `notes`. Other `pXX` levels are supported. Aliases
include `average`/`avg` for `mean`, `std` for `sd`, `minimum`/`p0` for `min`
and `maximum`/`p100` for `max`.

| Numeric form | Required statistics | Sampling |
|---|---|---|
| Fixed | `value` | Supplied value |
| Normal | `mean, sd` | Normal, truncated to semantic/physical bounds where applicable |
| Bounded normal | `mean, sd, min, max` | Truncated within bounds |
| Bounded normal with inferred SD | `min, mean, max` | Uses `sd = (max - min) / 4` |
| Uniform | `min, max` | Uniform between endpoints |
| Percentile | `min`, one or more `pXX`, `max` | Piecewise-linear inverse CDF |

Validation rejects a fixed `value` mixed with statistics, unpaired `min`/`max`,
percentiles combined with `mean`/`sd`, missing percentile endpoints, nonfinite
values, negative SD, unordered bounds and nonmonotonic percentiles. The same
rules apply to AFO wide-format parameters. For example, plain `count` cannot
coexist with populated `count_value` or other `count_*` statistics.

Without `sample_group`, a NULL-pid default is drawn independently for each
parcel. An inherited HUC/domain row automatically shares a draw among parcels
using that row, separately for each variable and natural key. Explicit
`sample_group` can share draws across rows of the same variable. Draws are
resampled each scenario and grouping agrees between serial and parallel runs.
Classification and selection/delivery-weight tables accept fixed values only.

`common.statistics_validation` validates distribution shape and
`config.input_distributions` applies parameter bounds during preparation.
Preparing scalar/statistics mappings before workers start does not freeze
stochastic values across realizations.

The supplied means, endpoints and percentile values must respect the variable's
physical domain. Standard deviation is validated as a nonnegative spread.
Normal sampling is truncated at the domain boundary instead of accepting
out-of-domain scientific inputs.

| Quantity | Physical domain |
|---|---|
| Load rates, concentrations, costs, rainfall, rain days and RUSLE factors | Nonnegative |
| Rainfall/runoff-day/infiltration fractions and delivery ratios | 0–1 |
| Curve number | Greater than 0 and at most 100 |
| Initial abstraction ratio | 0–0.20 |
| Sediment nutrient percentages | 0–100 |
| BMP efficiency | At most 1, with negative values permitted |

For example, these parcel rows define a default precipitation distribution and
a complete override for parcel 127 in `input_annual_precip_in`.

```text
pid    mean    sd    min    max    units
NULL   42      3     34     50     in/year
127    46      2     40     52     in/year
```

If an assigned HUC also supplies this variable, its row replaces the NULL-pid
default for inheriting parcels, while parcel 127 retains its exact override.
All parcels inheriting that HUC row share its sampled precipitation within a
scenario. This dependence is part of the scientific specification, and differs
from independently sampling the same marginal distribution for every parcel.

## Scientific variable tables

Each variable occupies a dedicated `input_*` table. Parcel-side keys are listed
below, with the HUC/domain substitutions defined above. Supported parcel
defaults use SQL NULL for `pid` and exact integer PIDs override them.

| Tables | Parcel keys | Values and units |
|---|---|---|
| `input_pollutant_load_rate` | `pid, pollutant`, optional `pathway` | Statistical annual rates, kg/ha/year |
| `input_selection_weight` | `pid` | Fixed, nonnegative selection weights |
| `input_avg_rain_in` | `pid` | Direct PLET event rainfall, inches/event |
| `input_annual_precip_in` | `pid` | Annual rainfall, inches/year, for derived forcing |
| `input_rain_days` | `pid` | Rain days/year |
| `input_rain_correction_fraction`, `input_runoff_day_fraction` | `pid` | Rainfall and runoff-day fractions |
| `input_land_cover`, `input_hsg` | `pid` | Fixed PLET classifications |
| `input_ia_ratio` | `pid` | Initial abstraction ratio |
| `input_curve_number`, `input_infiltration_fraction` | `land_cover, hsg`, optional `pid` | Numeric lookup definitions for each used pair |
| `input_rusle_r`, `input_rusle_k`, `input_rusle_ls`, `input_rusle_c`, `input_rusle_p` | `pid` | Factors whose product is US tons/acre/year |
| `input_sediment_delivery_ratio`, `input_enrichment_ratio` | `pid` | Sediment delivery fraction and enrichment multiplier |
| `input_sediment_n_pct`, `input_sediment_p_pct` | `pid` | Nutrient mass percentages in sediment |
| `input_surface_concentration`, `input_subsurface_concentration` | `pid, pollutant` | mg/L, with pathway implied by table name |

Statistical mode requires effective load-rate coverage for all parcels and
pollutants. For PLET, every used land-cover/HSG pair needs both lookup variables.
Direct `avg_rain_in` or derived `annual_precip_in` with
`rain_correction_fraction` supplies rainfall. Both forms need `rain_days` and
`runoff_day_fraction`. [Formulation equations](model_overview.md#annual-equations-and-units)
define concentration requirements, fallback TSS behavior and optional defaults.

### Delivery-ratio variables

`input_sdr_f_to_s`, `input_sdr_s_to_o`, `input_ndr_f_to_s` and
`input_ndr_s_to_o` are fixed fractions in [0, 1], keyed by `pid, oid`.
An exact row overrides a default with both keys NULL. A parcel-scope row with
only one NULL key is invalid. An absent table uses neutral value 1.0.
TSS uses the product of the two SDR coefficients and other pollutants use
both NDR coefficients.

## BMP efficiency and cost CSVs

`bmp_efficiency` defines response values/distributions by `cps`, `pollutant`
and, when applicable, `pathway`. Every statistical pathway needs coverage for
every configured CPS/pollutant combination. PLET requires surface coverage
and fills missing or unusable correctly labeled subsurface rows with zero.

Each `bmp_cost` row is an additive component for a CPS. Multiple rows can share
`cps` with unique `cost_component` names. Omitting the name defines one `total`
component. Each placement draws every component independently, scales it by
its realized quantity and unit, then sums components into `cost_usd`. Units
include `USD/ha`, `USD/m` and `USD/project`. `citations` and `notes` are metadata
and have no sampling effect.

```csv
cps,cost_component,unit,value
340,seed,USD/ha,55
340,establishment,USD/ha,50
```

## Native annual outputs and replay

The native `outputs` directory must be new or empty and separate from inputs
and replay sources. `run_manifest.json` records status, requested/completed
scenario counts and collected scientific filenames. An incomplete manifest
can accompany partial results and does not establish a completed ensemble.
Its file inventory excludes the manifest itself and later CLI plots.

| Output | Content |
|---|---|
| `bmps/s{scenario}.parquet` | Placements, costs and signed removed mass |
| `parcels/s{scenario}.parquet` | Parcel pre/post load rates, kg/ha/year |
| `load_parameters/s{scenario}.parquet` | PLET/RUSLE diagnostics |
| `scenario_metrics/s{scenario}.parquet` | Scenario metrics |
| `outlet_trajectories/all_scenarios.parquet` | Cumulative delivered reductions |
| `scenario_definitions/s{scenario}.json` | Versioned sampled realization for replay |
| `afo_manure_assignments/s{scenario}.parquet`, `afo_load_components/s{scenario}.parquet` | AFO assignments and components when records exist |
| `afo_mass_ledger/s{scenario}.parquet`, `afo_operation_budgets/s{scenario}.parquet` | AFO mass accounting when records exist |
| `afo_manure_bmp_effects/s{scenario}.parquet` | Mass-based BMP effects when records exist |

Logs and summary plots accompany these artifacts. Selected-backend JSON uses
a separate format described in [annual execution](annual_execution.md).

`removed_mass_{pollutant}_kg` is signed pre-delivery removal summed across all
treated parcels for one year. Outlet trajectory `total` is the cumulative
signed change in delivered mass after each affected parcel's delivery factors.
`target` and `mean` trajectories divide that reduction by the corresponding
positive reference load and multiply by 100. Negative values indicate an
increase in loading. [BMP accounting](bmp_simulation.md#bmp-removal-and-outlet-delivered-reductions)
provides the equations and interpretation limits.

`--scenario-replay-dir` reuses sampled placements, designs, treatment fractions,
efficiencies, recovery gains and costs from `scenario_definitions`. Replay
requires the same inputs, seed, scenario count and approved formulation. It
regenerates stochastic baseline inputs using the original scenario seed.
Modified or cross-model realization definitions are unsupported. Use the
fixed-inventory study workflow for comparisons across formulations.
