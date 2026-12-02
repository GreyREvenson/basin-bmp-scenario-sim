# GIS-based BMP implementation strategies

[Documentation index](index.md) | [Standalone generation](standalone_generation.md)

For water-quality BMP planning, the parcel domain, eligible practices and drainage network often already exist in GIS. The standalone generator can read these directly from a GeoPackage, without pollutant inputs or a scientific model. This is equally applicable to other spatially distributed environmental management studies.

## Configure the source

In an otherwise ordinary strategy YAML, replace the entire inline `parcels` list with:

```yaml
parcel_source:
  path: landscape.gpkg
  parcel_table: parcels
  eligibility_table: bmp_eligibility
  weight_table: input_selection_weight
  downstream_table: parcel_down
```

The path is relative to the strategy YAML (absolute paths are also allowed). All listed tables reside in the same GeoPackage. Table names are configurable, column names below are exact. The database is opened read-only and no pollutant, outlet or AFO attributes are consulted. Without `domain_path`, use a GeoPackage already prepared for the intended study area. Boundary clipping and metric CRS selection are available when an explicit domain is supplied (below). Drainage derivation and land-use eligibility inference remain user responsibilities.

| Table | Required columns | Rules |
|---|---|---|
| `parcels` (default) | `pid`, `area_ha`, `perim_m` | Unique parcel IDs, positive finite dimensions; hectares and metres |
| Configured `eligibility_table` | `pid`, `cps` | One row per eligible parcel/practice pair; unlisted pairs are ineligible |
| Optional `weight_table` | `pid`, `value` | Exactly one finite nonnegative weight per parcel; omission means uniform weight 1 |
| Optional `downstream_table` | `pid`, `pid_down` | Immediate source-to-downstream links; at most one per source; absent rows or null targets represent terminals |

IDs may be text or integers and are normalized to strings without stripping leading zeros. All references must resolve to the parcel domain; duplicate pairs, missing weights, unknown practice codes and cyclic drainage are rejected. Parcels with no eligible practices or zero weights remain part of the physical domain and may contribute to wetland treatment. Wetland designs require an explicit downstream table. Omitting it is allowed only when no configured practice uses wetland designs. If the actual downstream network leaves the domain, explicitly prepare the desired domain boundary and terminal links before running.

Instead of an eligibility table, explicitly set `default_eligible_cps: [340, 412]` to apply the same eligible practices to every parcel. Exactly one of `eligibility_table` or `default_eligible_cps` is required. Uniform eligibility is an assumption, not an inferred property of the landscape. The list may be empty. Selection weights are relative weights, not independent adoption probabilities.

Attribute-only ingestion uses Python's standard SQLite library. A feature layer may contain geometry, but the loader reads only the declared columns. A GeoPackage attribute table with precomputed dimensions works as well.

## Derive physical dimensions from polygons

If the feature layer has no `area_ha` or `perim_m` columns, specify a suitable local projected CRS with metre units:

```yaml
parcel_source:
  path: landscape.gpkg
  geometry_crs: 'EPSG:26916'
  eligibility_table: bmp_eligibility
  downstream_table: parcel_down
```

Install the optional GIS packages (`python -m pip install fiona "shapely>=2.1" pyproj`) or the bundled-model extra (`python -m pip install -e ".[native]"`). The generator uses the declared source CRS and projects each valid polygon/multipolygon to the selected CRS, measures planar area in hectares and perimeter in metres, and matches features by PID (including integer primary-key feature IDs). Geographic and non-metre target CRSs are rejected. Choose a projection appropriate to your own region and area/length accuracy needs. Existing dimension columns are ignored when `geometry_crs` is supplied. The generator does not repair invalid geometry or calculate exact BMP footprints.

GeoPackage parcels are sorted by numeric-like PID, otherwise lexically, for stable seeded generation independent of database row order. Inline strategy order remains meaningful. When comparing with inline data, match the resolved parcel order and dimensions. To evaluate these inventories with a bundled scientific model, use the same prepared domain and the [fixed-inventory adapter](bundled_models/independent_inventory.md).

### Match a scientific model's complete landscape

For water-quality evaluation using the bundled annual models, prefer the domain-clipped source:

```yaml
parcel_source:
  path: parcels.gpkg
  domain_path: domain.gpkg
  downstream_table: parcel_down
  default_eligible_cps: [340]
```

`domain_path` is a GeoPackage boundary (the `domain` layer if present, otherwise the default spatial layer), relative to the strategy YAML. Install `.[native]` for this mode. The shared geometry preparation projects parcels to the domain's metric analysis CRS, intersects parcels with the domain, and measures the resulting polygons. The source's parcel IDs and table references are checked before clipping; edges leaving the modeled domain are dropped. The explicit downstream table is required even if empty. Do not specify `geometry_crs` together with `domain_path`. Eligibility and weight tables are still read from the parcel source, not the boundary source.

The resolved strategy declares `complete_landscape: true`; each generated inventory includes `landscape_sha256`, the order-independent fingerprint of all normalized parcel IDs, exact numeric areas/perimeters and immediate downstream relationships. The bundled evaluator verifies it before initializing scientific response state. This is a fingerprint of prepared attributes and connectivity, not raw geometry or a substitute for scientific siting validation. GIS library or projection changes that alter floating-point dimensions can require regeneration. Independently supplied or subset inventories without this field still receive placement-specific validation, but do not assert complete-domain equality.

## Generate and join inventories to GIS

Set `workflow: decoupled` and `gis_tables: true` in the study configuration (remove its `streaming` block), then use `basin-bmp-run` and `basin-bmp-report`. For GIS-only generation, see [advanced commands](advanced_commands.md#decoupled-execution).

The GIS table option works for inline and GeoPackage strategies. It writes two normalized UTF-8 CSV files in addition to the authoritative inventory JSON files:

| Table | Row grain | Columns |
|---|---|---|
| `placements.csv` | One accepted BMP per realization | `realization_id`, `placement_id`, `pid`, `cps`, `design_family`, `cost_quantity_ha`, `cost_usd`, `feature_id` |
| `treatments.csv` | One treated parcel per accepted BMP per realization | `realization_id`, `placement_id`, `host_pid`, `cps`, `pid`, `fraction` |

The pair (`realization_id`, `placement_id`) identifies a BMP within the ensemble. Blank cost means unknown, not zero. `feature_id` is blank for ordinary parcel practices; for feature designs, join to independently supplied facility geometry by `feature_id`. Feature installations do not create parcel-treatment rows. Supply feature dimensions and eligibility in the inline `features` list described in the [standalone guide](standalone_generation.md#sub-parcel-implementation-features); GeoPackage ingestion currently reads the parcel domain, not a separate facility layer. Zero-placement realizations appear in their JSON records but have no CSV rows. The CSVs are GIS join tables rather than complete copies of the inventory: detailed design metadata remains in JSON. Load the tables in your GIS, explicitly keeping identifiers as text to preserve leading zeros, filter to the desired realization or aggregate across realizations, and join `pid` to the source parcel geometry. A single parcel can occur multiple times, so use a one-to-many join or aggregate before joining. `treatments.csv` identifies impacted parcels, which need not host the BMP. Fractions are per placement; do not sum overlapping treatment fractions as unique area. No geometry is fabricated. If opening CSVs in spreadsheet software, import identifier fields as text, not formulas.

## Provenance and reproducibility

The CLI retains the exact input `strategy.yaml`, plus `resolved_strategy.yaml` containing the normalized, fully inline strategy used for generation. The complete manifest records the source path/hash, resolved strategy hash, prepared-landscape fingerprint, output inventory hashes and optional CSV hashes. A supplied domain GeoPackage is separately hashed, protected against output collisions, and rechecked before completion. The database is checked before/after preparation and before completion; active WAL/rollback journals are rejected. Keep the source file and strategy unchanged during the run. Changes reversed between hash checks cannot be detected. A failed or contaminated run is not marked complete. The original source path is protected from output collisions, including SQLite companions.

The resolved strategy can be used to reproduce inventories without the original GeoPackage, using the same software environment and seeds. The independent evaluator checks its recorded hash without requiring the original GIS file; the source GIS is still needed for map joins and may be needed by a scientific evaluator as a separate declared asset. The optional CSV tables are convenience outputs, not inputs to scientific evaluation.

## East Fork example

With GIS dependencies installed, use the statistical deterministic study and set `workflow: decoupled` and `gis_tables: true` as above. Run the study with the two primary commands.

The example reads the distributed East Fork parcel layer, selection weights and drainage network, clips to the same boundary and uses the same metric CRS as the bundled scientific models. It generates 12 inventories with up to 20 cover crop implementations each. Its uniform eligibility and cost distributions are illustrative assumptions, not an assessment of site-level suitability or actual implementation costs. To generate only these inventories without water-quality simulation, use the individual generation command. See the [East Fork examples](../examples/east_fork/readme.md) for bundled scientific model demonstrations.
