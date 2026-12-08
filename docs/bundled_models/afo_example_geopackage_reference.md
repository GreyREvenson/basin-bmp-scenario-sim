# Reference for the example AFO GeoPackages

The four primary East Fork model configurations integrate mass-based AFO loading; the PLET/RUSLE formulation also retains an alternative concentration-increment input package. Locations, animal counts, nutrient coefficients and hydrology are synthetic, not a surveyed inventory or calibrated export factors. Paths below are relative to `examples/east_fork/`.

| Formulation and method | GeoPackage | Necessary AFO tables |
|---|---|---|
| PLET concentration increment (alternative) | `plet_rusle/reference/afo_concentration.gpkg` | `afo_operations`, `afo_animals`, `afo_manure_fields`, `afo_manure_concentration_increments` |
| Mass-based PLET, Option A | `plet_rusle/{deterministic,stochastic}/animal_operations.gpkg` | `afo_operations`, `afo_animals`, `afo_manure_fields`, `afo_manure_management` |
| Mass-based statistical, Option A | `statistical/{deterministic,stochastic}/animal_operations.gpkg` | `afo_operations`, `afo_animals`, `afo_manure_fields`, `afo_manure_management`, `afo_field_eligibility`, `afo_hydrology` |

Fixed input sets use the original median field count and fixed reference mean excretion coefficients; stochastic input sets retain the original count distribution and reference excretion variability. Each primary model directory contains its own `excretion_factors.csv`, selected explicitly by its `formulation.yaml` and automatically discovered by the evaluation runner. The table matches that directory’s deterministic or stochastic parameterization.

## Common input columns

- `afo_operations`: `afo_id`, `pid`, `feedlot_area_ha`, `paved_pct`,
  `allocation`, `n_fields_min`, `n_fields_p50`, `n_fields_max`. The last three
  columns define the field-count distribution for the sampled operation; they
  are necessarily null for the explicitly assigned operation. `selection` is
  omitted because all examples use the loader's `nearest` default.
- `afo_animals`: `afo_id`, `species`, `count`, `factor_tn`, `factor_tp`.
  The TN/TP feedlot animal-equivalence factors are required to retain direct
  feedlot TN and TP loading. `factor_bod` is omitted because BOD is **not** an
  example pollutant, and TSS has no such required equivalent-animal factor.
- `afo_manure_fields`: `afo_id`, `pid`. Only explicit receiving fields are
  listed; sampled operations use modeled eligible land instead.

## Mode-dependent input columns

- PLET-style `afo_operations.manure_months` is retained **only** in
  `afo_concentration.gpkg`, because the PLET method actively
  uses it. The PLET-style `afo_manure_concentration_increments` has
  `land_cover`, `pollutant`, `value` and covers cropland/pastureland for TN/TP.
- The mass-based packages **omit** `manure_months` and the entire PLET-style
  concentration-increment table. Their `afo_manure_management` has `afo_id`,
  `tn_surface_export_fraction`, `tp_surface_export_fraction`,
  `collection_fraction`, `export_fraction`, `n_retention_fraction`, and
  `p_retention_fraction`. All four handling fractions actively affect the
  applied nutrient budget and are intentionally retained.
- **Statistical only**: `afo_field_eligibility` has `pid`, `eligible`; the table lists
  parcels 1 through 4 as eligible for manure-field selection within the 2,563-parcel example landscape. `afo_hydrology` has `pid`,
  `annual_precip_mm`: a single NULL-pid domain-default row covers the
  feedlot hosts. A PLET-style annual feedlot runoff is derived from that
  precipitation using the CN corresponding to paved percentage and documented
  default rain-day/correction assumptions. The Option A manure-field export
  does not require `annual_runoff_mm` or HUC12 IDs; neither is included.
  `feedlot_runoff_mm` is not an accepted input.

All packages omit the old unrelated `example_marker` layer. Instead,
`afo_operations` is an actual spatial POINT feature layer in EPSG:4326. Its
geometry is the centroid of the host parcel polygon joined on `pid` in the
example's configured parcels GeoPackage. Those points are synthetic mapping
aids, **not surveyed AFO locations**. The remaining AFO tables are nonspatial
attribute layers; every input layer has a `notes` column describing its own
example rows and providing units/citations where possible. There are no
stand-alone `input_column_guide` or `input_record_notes` tables. See
[afo_example_metadata.md](afo_example_metadata.md).

## Opt-in runoff adjustment

The PLET mass-based example can activate Option B by setting
`manure_loading.runoff_adjusted_export: true` and a positive
`reference_runoff_mm` in YAML; field runoff is calculated from PLET inputs.

The statistical example intentionally ships **without** `annual_runoff_mm`.
To enable Option B, add valid annual receiving-field runoff depths (or
supported distributions) to its `afo_hydrology` table and set the same two
YAML options. Otherwise the loader will correctly reject the incomplete
Option B inputs. Do **not** introduce runoff dependency into Option A.

## Inspection and validation

The four mass-based packages and the alternative concentration-increment package are distributed with the examples and can be
inspected in QGIS or SQLite. They do not include the optional
`afo_feedlot_manure_effects` table, so their feedlot BMPs do not change manure
collection. To model manure capture, add the optional operation/CPS rows as
described in [mass-based AFO](afo_mass_based.md); input values need defensible
site-specific justification. When updating an example, confirm its SQLite
integrity, AFO table and column inventory, required row-specific `notes`, and
`gpkg_contents` feature/attribute registration. Verify that every operation's
point geometry remains consistent with its configured host `pid` parcel.

Run the configured example and inspect its AFO outputs, particularly
`afo_manure_assignments`, `afo_mass_ledger`, `afo_operation_budgets` and
`afo_load_components` for the mass-based modes. The included values are
synthetic; update the explanatory notes whenever changing numeric inputs.
