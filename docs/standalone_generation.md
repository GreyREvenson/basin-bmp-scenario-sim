# Standalone BMP inventory generation

[Documentation index](index.md) | [Framework architecture](framework_architecture.md)

For a runnable example, see the [independent workflow tutorial](../examples/independent/readme.md).

Generate spatially explicit realizations of individual BMP implementations **without an environmental model**. The generator requires parcel identifiers, physical dimensions, practice eligibility and selection weights, not pollutant inputs, load generation modes, efficiencies, outlets, or a BMI backend.

Use this workflow to study implementation uncertainty alone, generate inventories for independent scientific models, or compare outcomes for the same physical realizations under alternative model structures. A deterministic model can evaluate each inventory; a parameter-perturbed deterministic model or a stochastic model can additionally represent environmental and performance uncertainty. The standalone generator does not evaluate environmental outcomes or assign performance/failure draws.

## Run a strategy

For a complete study, use `basin-bmp-run` and `basin-bmp-report` with a [study configuration](study_execution.md). For inventory-only generation without a scientific evaluator, use the [individual generation command](advanced_commands.md#decoupled-execution) instead.

Save the following as `strategy.yaml`. All numbers are illustrative, not recommended cost or adoption estimates.

```yaml
schema_version: 1
base_seed: 42
n_realizations: 100
max_placements: 2
# Optional hard cost cap; omit if not needed.
budget_usd: 5000
buffer_depth_ft: 35
deterministic_design: false
practices:
  - cps: 340
    weight: 2
    cost_components:
      - unit: usd/ha
        statistics: {min: 50, max: 100}
  - cps: 412
    weight: 1
    cost_components:
      - unit: usd/m
        statistics: {value: 12}
      - unit: usd/project
        statistics: {value: 100}
parcels:
  - pid: "field-A"
    area_ha: 8.2
    perim_m: 1200
    weight: 1
    eligible_cps: [340, 412]
  - pid: "field-B"
    area_ha: 4.1
    perim_m: 800
    weight: 2
    eligible_cps: [340]
```

### Strategy schema

Required top-level keys: `schema_version` (1), `base_seed` (integer 0 through 2^64-1), `n_realizations` (positive integer), `max_placements` (nonnegative integer), `practices`, and exactly one of `parcels` or `parcel_source`. Optional keys: `cost_table` (component-cost CSV path, resolved before strategy validation), `budget_usd` (nonnegative), `buffer_depth_ft` (positive, default 35), `deterministic_design` (boolean, default false), `complete_landscape` (boolean, default false; requires explicit `downstream_pid` for all parcels), and `features` (optional list of sub-parcel implementation sites). Unknown keys and duplicate YAML keys are rejected. Costs use USD; area and perimeter are in hectares and meters. All numeric quantities must be finite.

Each practice specifies a unique positive integer `cps`, nonnegative relative `weight`, and optional `cost_components` and `design_family`. Each parcel specifies a unique `pid` (string or integer, normalized to string), positive `area_ha` and `perim_m`, nonnegative relative `weight`, and a list `eligible_cps` of distinct configured practice codes. The list may be empty; zero-weight parcels or practices are not sampled. A parcel may host different practices but a parcel/CPS pair cannot be repeated. Parcel and practice list order is part of the strategy for seeded reproducibility. Selection weights are relative sampling weights, **not independent adoption probabilities**.

At each step, draw a parcel among active parcels, then a practice among its remaining eligible practices, renormalizing the respective weights. Consume that pair only when the placement is accepted. The physical design uses the same design algorithms as coupled generation (wetland, grassed waterway, generic in-field). By default, known codes use the built-in physical design family and unknown codes use a generic full-host design. To use an existing design algorithm for another positive integer practice identifier, explicitly specify `design_family: infield`, `grassed`, or `wetland`. This selects physical geometry and treatment fractions only; it does not assign a scientific response method. For example, a custom code `8001` can use `design_family: grassed` with length-based costing. `deterministic_design` fixes the built-in design assumptions but does not disable stochastic placement. Designs are simplified treatment representations, not precise construction footprints.

For any practice using the wetland design family (including default CPS 656/657), every parcel must include `downstream_pid` (another listed parcel or `null` for a terminal parcel); this directed graph must be acyclic. Include upstream parcels that cannot host BMPs, so they can still be included in wetland treatment. The design heuristics use the supplied connectivity and areas. For other practices, downstream relationships are optional. Eligibility is explicitly user-owned; no native AFO inventory is needed or inferred. Sub-parcel facilities can be specified independently as described below; detailed siting constraints remain user-owned.

Costs are optional. A practice's `cost_components` list contains additive components, each with `unit` (`usd/ha`, `usd/project`, or `usd/m` for a grassed or feature practice) and `statistics`. Use canonical statistics: `value`, `mean` + `sd` (optionally `min` + `max`), or `min` + `max` (optionally percentile keys `p1` through `p99`). Distributions and all supplied rates are validated before simulation; normal draws are truncated to the nonnegative domain. Rates are sampled independently per placement and component. Area rates use the realized cost area, length rates the realized buffer length or supplied feature length, and project rates one project. An omitted component list means **unknown cost**, exported as `null`; an explicitly empty list represents zero cost. If any implemented practice has unknown cost, the total is `null`. A budget requires defined costs for every selectable practice.


For file-backed studies, prefer `cost_table: bmp_cost.csv` at the strategy's top level instead of embedding cost components. The file is relative to the strategy YAML (or the enclosing study for inline strategies). It uses the same component-cost schema as the bundled coupled workflow: `cps`, `cost_component`, `unit` and fixed `value` or distribution statistics such as `min,p05,p50,p95,max`. Components are additive and sampled in table row order. Supported cost units are converted to canonical USD/ha, USD/m or USD/project. Cite sources in optional metadata columns. Do not mix inline `cost_components` with `cost_table`; a practice without a matching row has unknown cost, not zero cost. The CSV is hashed before and after generation and the resolved strategy captures the normalized costs, so changing the table requires a new run. See the [East Fork study](../examples/east_fork/readme.md) for examples.

A realization stops upon reaching `max_placements`, exhausting eligible pairs, or encountering the first placement whose cost would exceed the remaining budget. The rejected placement is not included and the generator does not search for a cheaper substitute. The budget is a hard cap (unlike stop-after-crossing policies in some coupled configurations). This is not a budget optimization or a target-based adaptive strategy. A realization can legitimately contain zero BMPs.

## Sub-parcel implementation features

An intervention need not occupy an entire parcel. Define a practice with `design_family: feature` and explicitly enumerate eligible physical features. For instance, this complete illustrative strategy generates installations on two independently identifiable facilities sharing a host parcel:

```yaml
schema_version: 1
base_seed: 42
n_realizations: 100
max_placements: 2
practices:
  - cps: 313
    weight: 1
    design_family: feature
    cost_components:
      - unit: usd/ha
        statistics: {value: 1000}
      - unit: usd/m
        statistics: {value: 20}
parcels:
  - pid: field-A
    area_ha: 20
    perim_m: 1800
    weight: 1
    eligible_cps: []
features:
  - feature_id: facility-A
    pid: field-A
    area_ha: 0.5
    length_m: 100
    weight: 1
    eligible_cps: [313]
  - feature_id: facility-B
    pid: field-A
    area_ha: 0.25
    length_m: 60
    weight: 1
    eligible_cps: [313]
```

Every feature needs a unique `feature_id` (integer or string, normalized to string), host `pid`, nonnegative relative `weight`, distinct `eligible_cps`, and at least one positive dimension (`area_ha` or `length_m`). An area may not exceed the host parcel area. Area- and length-based rates require the corresponding dimension on each eligible feature. Dimensions are fixed, independently supplied quantities, not automatically derived facility footprints or engineering designs. The generator does not infer overlaps, facility eligibility, or dimensions from a scientific model. It supports an inline feature list alongside either inline parcels or a GeoPackage parcel source.

Feature practices can only be eligible on features, and ordinary parcel practices can only be eligible on parcels. The selector uses the relative weights of all active implementation sites (parcels and features), then draws an eligible practice conditional on the site. A site/practice pair is consumed once; different features on the same host can receive the same practice. Feature list order is part of seeded generation. Adding features changes the selection universe. Existing parcel-only strategies retain their original sampling policy.

A feature placement includes `feature_id` and the host `pid`. Its `design.family` is `feature`, `metadata` contains its supplied dimensions, `cost_quantity_ha` equals the feature area (zero when area is unspecified), and `treated` is empty: no parcel-level treatment fraction is implied by installing a facility practice. The cost is based on feature dimensions, never the whole parcel. Scientific evaluators interpret the feature identity and determine its environmental consequences. The bundled annual adapter supports features targeting configured AFOs, subject to the [native source-targeting restrictions](bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices).

## GeoPackage-backed landscapes and GIS export

For a watershed with many parcels, replace the inline `parcels` list with an explicit GeoPackage source. See the [GIS workflow](gis_workflow.md) for table schemas, eligibility, drainage, projected geometry measurement, output joins and a runnable East Fork example. Attribute-only ingestion needs no additional packages. Geometry measurement requires the optional GIS dependencies.

## Output and reproducibility

The output directory must be new or empty. The CLI writes a copy of the exact strategy (`strategy.yaml`), `inventory_1.json`, `inventory_2.json`, etc., and `run_manifest.json`. The manifest records requested/completed realizations, the strategy SHA-256, the seed and stream policies, a framework/software inventory, and SHA-256 hashes of all inventory files. It remains `incomplete` if generation fails; use only complete ensembles for analyses requiring all realizations. The software inventory is checked again before marking the run complete; changes made and reversed between checks cannot be detected. No automatic overwrite or resume is supported.

Each inventory has `kind: bmp_inventory`, `schema_version: 1`, `realization_id`, `seed`, `stop_reason` (`placement_limit`, `eligibility_exhausted`, `budget_limit`), `bmp_count`, `total_cost_usd`, and an ordered `placements` array. Each placement has a realization-local `placement_id`, host `pid`, `cps`, `cost_usd`, and `design`. Feature placements also have `feature_id`. A design includes `family`, practice-specific `metadata`, `cost_quantity_ha` and `treated` (list of parcel IDs and fractions). The treatment list is authoritative; built-in metadata, treatment fractions and design dimensions must be consistent. Positive grassed treatment requires positive length and area, and wetland catchment area and upstream treatment must agree with the prepared landscape. Custom evaluator-defined design families can impose their own constraints. Inventories declaring a complete landscape also include `landscape_sha256`; see the [GIS workflow](gis_workflow.md). Join parcel IDs to the original GIS layer to obtain geometry. No scientific response, load reduction, failure outcome, or fabricated recovery gain is included. Preserve the source landscape and identifier mapping alongside inventories.

Every realization has its own uint64 child seed derived using NumPy SeedSequence. Within that realization, separate child RNG streams are used for physical selection/design and cost sampling. Changing cost assumptions therefore cannot change physical placement/design draws when budget is absent. A budget can change which placements are accepted. This workflow is independently reproducible and is not intended to reproduce the RNG ordering of coupled execution.

## Python API and independent evaluation

```python
from pathlib import Path
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.implementation.strategy_inputs import resolve_strategy
from basin_bmp_sim.implementation.strategy import ImplementationStrategy
from basin_bmp_sim.domain.inventory import validate_inventory

path = Path("strategy.yaml").resolve()
strategy = ImplementationStrategy(resolve_strategy(read_config(path), path.parent))
for realization_id, seed in enumerate(strategy.worker_seeds(), 1):
    inventory = strategy.generate(realization_id, seed)
    validate_inventory(inventory)  # also enforced by the generator
    # Pass this physical inventory to your own scientific model or export it.
```

For file-backed strategies, prefer the CLI when provenance and source-change checks are needed. The Python resolver loads the domain and optional cost table; callers using it directly must keep the database immutable and manage provenance themselves. The API validates once and creates fresh stochastic state per realization. The CLI writes one realization at a time rather than keeping the whole ensemble in memory. It currently generates serially.

The physical inventory format is distinct from the annual BMI coupled replay format, which carries model-specific response draws and recovery information. The coupled BMI drivers do not consume standalone inventories directly; use the [fixed-inventory annual water-quality adapter](bundled_models/independent_inventory.md) to evaluate compatible inventories (including explicitly declared feedlot practices) with the bundled scientific models. Independent scientific models can consume these inventories through the [independent evaluation interface and CLI](inventory_evaluation.md), which support arbitrary declared scalar environmental responses. Continue using coupled execution when subsequent implementation decisions need modeled feedback.

## Uncertainty interpretation

Placement and physical-design variability may describe aleatory variation conditional on an implementation strategy, epistemic uncertainty about future adoption/design, or both. Cost distributions may similarly represent variability or imperfect knowledge. Assigning a probability distribution does not by itself distinguish the two. Environmental and performance uncertainty are intentionally excluded from physical generation. Evaluating the same inventories with alternative scientific model structures can investigate structural (epistemic) uncertainty. More realizations reduce Monte Carlo estimation error, not necessarily uncertainty about the real system. The generator does not itself implement nested physical inventory generation. The [independent uncertainty experiment workflow](uncertainty_experiments.md) can cross its completed inventories with epistemic scientific parameter sets and repeated evaluations.

## Installation boundary

Standalone generation (including attribute-only GeoPackage ingestion) and independent evaluation use the core installation (NumPy, pandas and PyYAML). Install `.[native]` for the bundled annual watershed models and related geospatial/output tooling, or install Fiona, Shapely and pyproj separately to measure parcel polygons. A user evaluator can require additional packages of its own. A standalone design override does not alter native scientific response selection; coupled annual models still use their configured practice definitions. Domain-clipped GIS ingestion additionally requires GeoPandas. The version-1 inventory contract accepts an optional complete-landscape fingerprint.

For AFO-related water-quality evaluation, use explicit host-parcel eligibility and read the [feedlot source-targeting and cost restrictions](bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices) before generating inventories. Full-host infield area is not a feedlot construction footprint.
