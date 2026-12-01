# Evaluate physical BMP inventories for water quality

[Water-quality model reference](index.md) | [General evaluation interface](../inventory_evaluation.md)

The framework was developed to investigate the environmental and economic outcomes of water-quality BMP implementation strategies. The bundled statistical and PLET/RUSLE formulations can evaluate identical physical BMP inventories, so implementation variability can be investigated separately from uncertainty in load generation and BMP performance. This is one application of the general independent evaluation interface; users may instead supply their own scientific model.

## Select compatible scientific inputs

Install `python -m pip install -e ".[native]"`. Prepare and validate an [annual model configuration](configuration.md) for each scientific formulation. Generate inventories following the [physical strategy schema](../standalone_generation.md) and use the same inventory ensemble for both evaluators. The inventory's host and treated IDs must refer to the scientific model's hydrologic parcel domain. Use the same parcel areas, perimeters, drainage connections and interpretation of the physical design families in both configurations and the strategy. Use the [domain-clipped GIS workflow](../gis_workflow.md#match-a-scientific-models-complete-landscape) to prepare both workflows consistently. When a complete-landscape fingerprint is present, the evaluator verifies the full set of prepared parcel IDs, areas, perimeters and drainage links. It does not infer engineering siting suitability or prove that raw geometry is identical; the analyst remains responsible for scientific compatibility. It validates known IDs, configured CPS, physical family, host treatment, and applicable design geometry and upstream relationships.

An inventory without a complete-landscape fingerprint may cover only a subset of the model's parcels; the remaining parcels still contribute to the modeled baseline and scenario loads. The independent strategy determines which BMPs are implemented, not the native selection probabilities, budgets, ordering flags or limits. An infield BMP must cover its full host parcel. Grassed and wetland designs must contain their native metadata and consistent treatment fractions; a wetland's contributing parcels must be upstream of its host. The adapter applies the supplied treatments in inventory order without selecting or redesigning them.

## Evaluation configuration

This illustrative configuration assumes that `model.yaml` is a validated annual model YAML, that its referenced input files are as listed below, that its pollutants are TN, TP and TSS, and that it has outlet ID `O1`. Replace these values with the actual study files and outlet IDs. Declare **all scientific input assets** referenced by the native model YAML (including HUC inputs and AFO scientific inputs if specified). BMP cost and selection CSVs need not exist or be declared: the evaluator ignores them, parcel selection weights, native budget and execution settings, observed outlet targets/means, and AFO cost-dimension tables. Omit these unused files from `input_files`; every explicitly declared asset is still fingerprinted. The full hydrologic parcel domain and scientific parameter coverage remain required. You may declare a containing scientific input directory instead of listing each file, but keep outputs outside that directory. Scientific configuration paths are relative to the native YAML; evaluation asset paths are relative to the evaluation YAML.

```yaml
schema_version: 1
evaluation_base_seed: 901
factory: basin_bmp_sim.interfaces.annual_inventory_evaluator:create_evaluator
input_files:
  model_config: model.yaml
  domain: domain.gpkg
  parcels: parcels.gpkg
  outlets: outlets.gpkg
  efficiencies: bmp_efficiency.csv
metrics:
  - name: TN_export
    unit: kg/yr
    spatial_support: outlet
    location_ids: [O1]
    temporal_support: annual
    paired_baseline: true
  - name: TP_export
    unit: kg/yr
    spatial_support: outlet
    location_ids: [O1]
    temporal_support: annual
    paired_baseline: true
  - name: TSS_export
    unit: kg/yr
    spatial_support: outlet
    location_ids: [O1]
    temporal_support: annual
    paired_baseline: true
targets:
  - name: nitrogen_reduction
    metric: TN_export
    location: O1
    quantity: change
    operator: '<='
    threshold: -100
```

The adapter emits a metric named `<pollutant>_export` for **each** configured pollutant (using the model's normalized pollutant name), with paired baseline and scenario values at **all** configured outlet IDs. Declare exactly those names and locations, canonical `unit: kg/yr`, `spatial_support: outlet`, `temporal_support: annual`, and `paired_baseline: true`. The adapter independently declares these semantics and the runner rejects mismatches before evaluation; it does not convert units. The example target means a reduction of at least 100 kg/year relative to the paired modeled baseline. It is illustrative, not a recommended target.

```bash
basin-bmp-generate strategy.yaml outputs/inventories
basin-bmp-evaluate evaluation_statistical.yaml outputs/inventories outputs/statistical
basin-bmp-evaluate evaluation_plet.yaml outputs/inventories outputs/plet
```

Use the same metrics, evaluation seed and experiment design in both evaluation YAMLs when planning a matched structural comparison. Change the model YAML and its declared scientific assets as needed. A seed alone does not establish matched physical forcing between different formulations.

## Scientific response and uncertainty

Each evaluation initializes a new scientific realization using the evaluation RNG. Baseline and scenario share its sampled load-generation state. The response implementation samples the configured pathway-specific BMP efficiencies and failure events and applies the fixed physical treatments sequentially, preserving the native scientific response equations and mass-accounting rules. No cost, selection or physical design draws occur during evaluation. The original inventory cost (including unknown cost) is retained in the generic evaluation output.

Outlet export is calculated by multiplying parcel areal load rates by parcel area and applying the configured parcel-to-outlet delivery coefficients. Nutrient and sediment delivery use their respective factors. Baseline export is the **modeled** delivered baseline, not the separately supplied observed outlet mean. The scenario export uses the final treated loads. Do not sum overlapping outlets as if they were disjoint. Change is scenario minus baseline; negative changes represent reduced export, and signed increases are possible.

A configuration with fixed load/efficiency distributions and no stochastic failures can evaluate implementation variability alone. The optional factory `parameters` mapping can override `bmp_fail_rate` and `bmp_fail_reduction` (the multiplier applied to efficiencies when failure occurs). For an illustrative epistemic uncertainty experiment, omit `bmp_fail_rate` from fixed factory parameters and add:

```yaml
parameters:
  bmp_fail_reduction: 0.25
experiment:
  parameter_sets: 5
  replicates: 10
  parameter_draws:
    bmp_fail_rate:
      classification: epistemic
      distribution: uniform
      low: 0.05
      high: 0.25
  sources:
    - name: bmp_failure
      classification: aleatory
      scope: bmp
      description: Conditional failure events for the sampled probability
```

The outer draw overrides the model YAML's failure probability, remains fixed within its parameter set and may be varied across the same inventories. The bounds and classification must be justified in real studies. Other uncertain scientific inputs are supplied through the native scientific input tables, not arbitrary YAML overrides. The evaluator uses a different RNG policy from coupled execution because it does not resample implementation, design or costs. Identical coupled/independent seeds alone do not imply numerical equivalence.

## Animal feeding operations and feedlot practices

AFOs can be included in fixed-inventory evaluation with the same scientific assumptions and input tables as in the coupled models: [concentration increments](animal_feeding_operations.md) with PLET, or [mass-based manure export](afo_mass_based.md) with PLET/RUSLE or statistical load generation. Declare the AFO GeoPackage and any custom excretion reference file among `input_files`. Each evaluation samples the native animal inventories, manure allocation and other uncertain inputs once for its baseline. Feedlot and field loads remain separate; ordinary field BMPs do not automatically remove the direct feedlot source. Where configured for the mass-based method, feedlot manure recovery may increase receiving-field nutrient export; those changes are included at the receiving parcels' outlets, with their own delivery factors. No recovery effect is inferred merely from the practice code.

When the model YAML defines `feedlot_bmp_cps`, the evaluation YAML must explicitly declare the same set of integer codes. For example, for a model with `feedlot_bmp_cps: [313]`:

```yaml
parameters:
  feedlot_practice_codes: [313]
```

This declaration prevents accidental use of a model with different source-targeting semantics. It is a fixed model integration parameter, not a sampled scientific parameter. It must agree with the model configuration even if a particular inventory has no feedlot practices. Omit it (or use an empty list) when no feedlot codes are configured. If comparing models, verify that their source-targeting semantics agree as well as their physical domains.

Use explicit standalone eligibility to restrict feedlot CPS codes to parcels hosting configured AFOs. The evaluator rejects a feedlot placement on any other parcel. A feedlot practice uses the existing full-host infield design as a **host/source marker**, not an assertion that the entire parcel is covered by the feedlot facility. The native scientific response acts only on the direct feedlot source in that host (including all configured operations on it), and uses configured operation/CPS recovery rules. Individual facilities sharing a parcel cannot be selected separately by the current inventory contract.

The standalone generator does not compute feedlot-specific cost areas or lengths. In particular, the full-host `cost_quantity_ha` is not the feedlot area. For these practices use externally established per-project costs (`usd/project`, with suitable uncertainty statistics if applicable), or leave costs unknown. Do not multiply whole-host area by a feedlot-specific unit-area cost. Use the coupled workflow if you need its native feedlot-specific dimensional costing or feedback-dependent placement. The evaluator does not recalculate the inventory costs, regardless of cost tables in the scientific model.

GIS treatment rows identify the host/source marker for a feedlot practice, not its engineered footprint or the manure-receiving fields subsequently affected by recovery. The latter are scientific consequences, not new physical BMP implementations. The inventory order determines the sequence of scientific response and recovery, as in the coupled workflow.

## Limitations

The independent adapter supports the bundled animal feeding operation (AFO) formulations under the source-targeting and physical-design restrictions described above. The adapter returns annual outlet exports, not all native parcel, pathway, BMP, AFO or trajectory diagnostics. It relies on the existing simplified physical design families and annual scientific assumptions; the general core can instead evaluate an inventory with a continuous, dynamic or non-water-quality model through a user-defined evaluator. Independent evaluation is serial. Neither the independent nor the coupled scientific formulations are calibrated by this software integration.
