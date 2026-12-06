# Bundled annual architecture

[Framework architecture](../framework_architecture.md) | [Bundled model index](index.md) | [Annual execution](annual_execution.md)

The bundled statistical and PLET/RUSLE formulations share annual scientific
kernels. They are available through the general whole-inventory evaluator and
through the optional native sequential workflow. Both now execute with direct
Python calls. The annual coordinator is an internal scientific implementation,
not a required interface for other models.

## Two entry points to the same scientific kernels

| Concern | Fixed-inventory evaluation | Native annual execution |
|---|---|---|
| Entry point | `science.annual.evaluator.create_evaluator` | `execution.annual.runner.AnnualEnsembleRunner` |
| Physical input | A previously realized physical inventory | Prepared selection, eligibility, design and cost inputs |
| Placement/design/cost draws during evaluation | None; inventory quantities/costs are retained | Interleaved with scientific response in the established native order |
| Scientific state | A fresh `AnnualScientificContext` and `AnnualModelRealization` per inventory call | A fresh scientific context/realization per native worker realization |
| Randomness | Independent evaluation seeds and named scientific streams | Historical native child seeds and one sequential shared worker RNG |
| Outputs | Declared metric values and optional per-BMP attribution | Detailed annual Parquet diagnostics, trajectories and completed replay records |
| Extension boundary | Public whole-inventory callable contract | Internal orchestration specific to bundled annual assumptions |

Fixed-inventory evaluation does not regenerate placements or designs or sample
costs. Both entry points apply each supplied/selected BMP to the remaining
annual scientific state. The response can therefore depend on placement order.
The native selector uses configured weights and eligibility; it does not
currently optimize scientific benefit or adapt its weights to the preceding
response. The runner stops on count, cumulative cost or exhaustion.

## Source ownership

All paths below are relative to `src/basin_bmp_sim/`.

| Owner | Responsibility |
|---|---|
| `config/annual/settings.py` | Normalize annual YAML, resolve file paths, apply defaults and validate settings. The fixed-inventory evaluator uses `scientific_config` to select its inputs. |
| `config/annual/validation_report.py` | Format a diagnostic summary of loaded annual inputs for Python callers. |
| `config/annual/assets.py` | Discover the formulation's nested assets before evaluator execution. |
| `config/annual/afo.py` | Read AFO GeoPackage tables and excretion factors. Prepare operation, animal and receiving-field records for use across realizations. |
| `config/annual/inputs.py` | Coordinate spatial, treatment and formulation inputs. Fixed-inventory evaluation loads science for the full modeled domain. |
| `config/annual/spatial.py`, `config/annual/delivery.py` | Build the modeled parcel network and load outlet delivery ratios. Both use the same source parcel–outlet relationships, including when the modeled domain clips parcels. |
| `config/annual/scopes.py`, `config/annual/tables.py`, `config/annual/geopackage_schema.py` | Resolve parcel, HUC and domain overrides, read input tables and check their declared schema. |
| `config/annual/plet_rusle.py`, `config/annual/plet_rusle_validation.py` | Assemble PLET/RUSLE inputs and validate parameter ranges and coverage for the selected pathways. |
| `config/annual/statistical.py` | Read statistical pollutant loads and pathway fractions and check load-rate coverage. |
| `config/annual/bmp_response.py`, `config/annual/strategy.py` | Read scientific BMP efficiencies in both workflows. The native workflow also reads selection probabilities and costs. |
| `science/annual/inputs.py` | Prepare the full hydrologic domain, scientific tables and lookup values in `PreparedAnnualInputs`. |
| `science/annual/context.py` | Prepared fields, scientific samplers and the worker random stream. |
| `science/annual/state.py` | Current pathway loads and the AFO source components, recovery records and hydrology draws for one realization. |
| `science/annual/realization.py` | `AnnualModelRealization`: baseline, sequential response, AFO changes, mass accounting and delivery. |
| `science/annual/evaluator.py` | Interpret a fixed physical inventory for annual science and extract declared metrics/attribution. |
| `science/formulations/registry.py`, `methods.py` and `builder.py` | The registry declares which process and BMP response IDs each formulation supports. The builder binds those IDs to callables for the annual realization. Process implementations are registered in `methods.py` and BMP responses in `science/bmp_response/registry.py`. |
| `science/formulations/statistical.py` | Sample statistical pathway loads for the annual baseline. |
| `science/formulations/plet_rusle/` | Parcel parameters and sampling, PLET/RUSLE state and baseline, surface/subsurface load assembly and parcel diagnostics. |
| `science/bmp_response/` | Sample efficiencies and failures, dispatch the in-field, grassed-waterway and wetland methods, and apply their effects to current pathway loads. |
| `science/hydrology/plet_runoff.py`, `science/hydrology/plet_infiltration.py` | Compute surface runoff and infiltration in inches for the PLET/RUSLE formulation. |
| `science/sediment/rusle_delivery.py` | Convert RUSLE soil loss to delivered sediment in kg/ha/year using the parcel sediment delivery ratio and configured multipliers. |
| `science/afo/`, `science/routing/`, `science/accounting/` | Animal feeding operations, outlet delivery and mass accounting. |
| `bmp_generation/` | Reusable physical selection, eligibility, design and cost algorithms. |
| `bmp_generation/annual_inputs.py` | Prepare eligible hosts, ordered practice weights and native cost inputs in `PreparedPlacementInputs`. |
| `execution/annual/context.py` | Detached native placement/configuration data, excluding scientific load arrays. |
| `execution/annual/generation.py` | Assemble native response inputs and complete placement cost/replay after scientific recovery. |
| `execution/annual/coordinator.py` | Direct sequencing, domain checks, completed response publication and failure handling. |
| `execution/annual/runner.py` | Schedule native realizations, apply the stopping policy and collect their trajectories. |
| `outputs/native_annual.py` | Reserve the run directory, write per-scenario replay and Parquet tables, and publish the manifest after trajectory collection. |
| `outputs/annual_replay.py` | Completed version-1 placement and annual replay records. |
| `outputs/annual_trajectories.py`, `analysis/annual/`, `analysis/reporting/` | Persisted trajectories, numerical annual summaries and figure rendering. |

The `implementation/` and `interfaces/` directories no longer exist. The
physical value types `PlacementChoice` and `BMPDesign` belong to
`domain/placement.py`. New scientific integrations do not implement an annual
BMI backend. They implement the [inventory evaluator](../model_integration.md).

## Native state and execution order

A fixed-inventory evaluator prepares `PreparedAnnualInputs` once per parameter
set. Its ordered geometry, outlet routing, upstream indices and scientific lookup
tables cover every modeled parcel. An upstream parcel can therefore contribute
to a wetland even when that parcel is ineligible for placement. The evaluator
computes the landscape fingerprint when it first receives an inventory that
declares one. Later comparisons reuse the fingerprint for that prepared domain.

The native ensemble additionally prepares `PreparedPlacementInputs` from the
validated strategy inputs. Each eligible host maps to its position in the full
parcel domain. The practice probabilities follow the supplied selection rows,
preserving the meaning of a seeded draw even when those rows are reordered.

Each worker constructs a scientific context and a placement context from these
records. The coordinator gives them one random generator so that physical choices,
scientific response, AFO recovery and cost draws follow their established order.

The established native order is:

| Stage | Operation |
|---|---|
| Before the first placement | Validate the native domain; initialize baseline annual loads and AFO state; check replay identity when applicable. |
| Selection | Choose an eligible parcel and practice. |
| Scientific draws | Sample pollutant/pathway efficiencies and failure state. |
| Physical design | Sample practice dimensions and treatment fractions. |
| Scientific application | Apply the practice to current loads; sample/apply AFO recovery where relevant. |
| Economic completion | Sample cost and create a completed `PlacementReplayRecord`. |
| Accounting/publication | Add cost to the native output record, reconcile signed mass changes and update delivered outlet effects. |

This order matters because the native route uses one sequential random stream.
The efficiency/failure sampler now has a scientific owner, but its position in
the native sequence is unchanged. Cost still follows recovery. The cost is
output/accounting information: `AnnualModelRealization.complete_placement`
requires only the pending scientific response, and the independent evaluator
supplies no placeholder economic value.

A placement failure prevents the coordinator from advancing or publishing a
completed replay. It does not roll back a partly mutated scientific context;
execution must restart with a fresh realization. Domain checks cover ordered
identities, geometry, selection alignment/probabilities and acyclic upstream
connectivity. Scientific publication checks include finite states and effects.
Negative removal can represent a valid load increase and is retained.

## Scientific state and its current limits

`AnnualModelRealization` owns the baseline and current total loads, the method
plan and an `AnnualResponseState`. BMPs in one realization update that same
response state in placement order. It holds the current pathway array and the
AFO source rates, operation budgets and recovery records used for attribution.
In PLET/RUSLE, the diagnostic state references the same current pathway array
and keeps a separate baseline snapshot. Groundwater loads belong to
the subsurface pathway. Scientific accounting can include receiving parcels
outside a feedlot BMP's host because recovered manure can increase field loads
elsewhere.

The method-plan builder resolves supported formulation/process choices at
initialization. Individual practices select a bound response method. The
registries define supported combinations and required inputs; they do not make
arbitrary equation combinations safe or scientifically interchangeable.

The prepared records have frozen fields. Workers treat their nested lookup
mappings and input tables as read-only. Sampled load arrays, pathway changes,
AFO ledgers and placement cursors belong to each realization.

Economic and scientific input loaders share the numeric checks in
`common.statistics_validation`. The `config.input_distributions` module
applies the bounds for the input table and any named annual parameter.
AFO input preparation normalizes fixed values and statistical distributions
before worker execution. Runtime physical checks, receiving-field eligibility,
capacity limits and per-realization shared-draw caches still apply.

The PLET/RUSLE concentration-increment method initializes manure effects in
`science.afo.concentration_increment`. Both annual formulations initialize
mass-based manure loads in `science.afo.mass_balance`. Each method draws the
animal counts once per realization in `science.afo.sampling` and selects
receivers in `science.afo.manure_allocation`. Feedlot runoff calculations
live in `science.afo.feedlot`. Later BMP placements update manure collection
and receiving-field loads through `science.afo.feedlot_recovery`. The native
runner uses `science.accounting.afo` to report operation budgets and parcel
load components.

## Replay and physical inventory are different records

`science.bmp_response.records.BMPResponseInputs` is a pending scientific request.
It has no cost. `outputs.annual_replay.PlacementReplayRecord` requires completed
cost and realized recovery gains; `AnnualReplayRecord` collects those records
with run identity, seed, domain digest and formulation mode.

Replay reuses recorded placement, design, efficiency, failure, recovery and cost
values. It still initializes the baseline from the original scientific inputs
and worker seed. Saving or collecting a completed replay makes no new random
draws. Version-1 JSON keys, including `scenario_id`, and the native
`scenario_definitions/sN.json` filenames remain unchanged.

A physical inventory omits model-specific response draws so the same physical
implementations can be evaluated under different scientific assumptions.
An annual replay cannot be substituted for that inventory. Equal root seeds
across native and independent execution do not imply equal realizations. See
[replay terminology](../terminology.md#what-is-an-annual-replay-record) and
[reproducibility](reproducibility_validation.md).

## Output and extension boundaries

The native command reserves a fresh output directory and writes a
`run_manifest.json` with the scientific output inventory and completion state.
It retains detailed BMP, parcel, load-parameter and AFO diagnostics where
applicable. Native CLI figures are rendered after the scientific run.
Previously completed annual ensemble JSON has separate readers and analysis
under `outputs.annual_ensemble` and `analysis.annual`; the removed selected
backend is not required to read it.

Use [the annual execution guide](annual_execution.md) for native commands and
migration, [run integrity](run_integrity.md) for output protections, and
[release verification](release_verification.md) for current software evidence.
An external scientific model should use the general evaluator and declare the
metrics it can actually calculate. The optional native coordinator does not
impose annual pollutant/pathway semantics on that integration.
