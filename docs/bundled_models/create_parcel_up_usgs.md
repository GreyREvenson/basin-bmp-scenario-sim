# Generate the required `parcel_down` table using WhiteboxTools and USGS 3DEP

`utils/create_parcel_down.py` computes a single *representative downstream*
parcel per source parcel, using a local DEM or downloading a USGS 3DEP DEM.
It preserves the existing local DEM, USGS tile caching and DEM selection paths.
Its GeoPackage output uses **`parcel_down(pid,pid_down)`**.

## Commands

```sh
python utils/create_parcel_down.py parcels.gpkg local_dem.tif
python utils/create_parcel_down.py parcels.gpkg --list-usgs-resolutions
python utils/create_parcel_down.py parcels.gpkg --usgs-resolution 30m
python utils/create_parcel_down.py parcels.gpkg local_dem.tif --no-gpkg-update --out parcel_down.csv
```

When no DEM is supplied, the script queries official USGS 3DEP index and
TNMAccess resources, presents resolutions, downloads tiles, projects and
mosaics the DEM, verifies raster validity and caches available metadata.

## Representative, acyclic downstream graph

WhiteboxTools conditions the DEM (`BreachDepressionsLeastCost` by default) and
computes D8 cell pointers. Each rasterized parcel cell is traced to the first
*different* parcel encountered downstream, or to the edge of the modeled
parcel dataset. Count only cells **originating** in each source parcel, not
upstream throughflow. The largest share wins, even if its share is less than
50%; exact ties use the **lower numerical PID**. If the largest destination is
outside the parcel dataset, the source becomes an outlet and gets no row.
Connections that would introduce parcel-level cycles are rejected; the
next-highest supported connection is considered. If no noncyclic connection
is available, the parcel has no downstream row. This whole-parcel approximation
is explicitly **not** fractional downstream load routing.

The selected relationship is written as `pid` (origin) and `pid_down`
(immediate recipient); the model reverses the table in memory for upstream
wetland traversal. No transitive upstream ancestry is stored in the GPKG.
The `parcel_down` table has an integer primary key `id`, and `pid` is
`UNIQUE`, so a source cannot have two downstream recipients. Valid downstream
outlets have **no row**. The table is rewritten transactionally while
preserving all other input tables. A successful rewrite also removes the
obsolete `parcel_up` table and its GeoPackage registration.

**Acyclicity is mandatory. Completeness is not.** The script writes `parcel_down`
automatically even when some parcels are unrasterized, outlet-like or
cycle-unresolved. It records all candidate drainage shares in the diagnostics
CSV (`<parcels_stem>_parcel_down_candidates.csv`). You do not need a separate
acceptance flag.

## Geometry and DEM safety checks

Before running WhiteboxTools, the utility rejects significant overlapping
parcel polygons (default threshold: `--max-overlap-m2 0.01`) and verifies
full parcel geometry coverage by a valid-data DEM. Validity includes both
Rasterio's NoData mask and **finite numeric elevation values** (no undeclared
NaN or positive/negative infinity). Partially intersected invalid raster
cells are checked by polygon-overlap area, not pixel-center inclusion. A local DEM that covers
only a corner of a parcel is invalid. Full coverage is different from cell
resolution: a fully covered parcel may still be too small to rasterize at
30 m, and this is documented as unresolved in the candidate diagnostics.

Missing, empty, or invalid parcel polygon geometries are rejected with
PID-level diagnostics before hydrologic processing. The utility does **not**
automatically `buffer(0)` or otherwise repair the input polygons, because
that could route over different boundaries from those retained in the
GeoPackage. Repair geometries explicitly in the source data and rerun.

`--layer`, `--id-field`, `--dem-buffer-m`, `--max-dem-cells`,
`--usgs-cache-dir`, and `--refresh-usgs-availability` remain available.
A fully checked source does not guarantee the representative whole-parcel
connection is the only real hydrologic route.

## Output finalization and failure behavior

The utility first generates and validates the connectivity graph, then stages
the candidate diagnostics CSV, optional normalized CSV, and JSON manifest in
temporary files beside their destinations. If staging fails, the existing
GeoPackage `parcel_down` table remains unchanged. When staging succeeds, the
GeoPackage table is updated transactionally and the staged reports are
published to their final paths.

The GeoPackage transaction and filesystem publication **cannot be one atomic
transaction**. If publishing an auxiliary file fails after the GeoPackage
commit, the command explicitly reports that `parcel_down WAS updated` and
identifies the failing output. An error after the commit does not imply that
the GeoPackage was rolled back; inspect the log and generated files before
rerunning. Output paths must be distinct and cannot overwrite the parcel
GeoPackage, DEM, or D8 pointer raster.

## Provenance

A JSON manifest (`<parcels_stem>_parcel_down_manifest.json` or
`--manifest-out`) records sorted parcel geometry fingerprint, DEM and D8
raster hashes, Whitebox settings, source/DEM metadata, selected graph count,
connection hash, and unresolved routing metrics. This allows a user to
recognize drainage outputs generated from an outdated parcel geometry layer.

## Local execution requirements

Install `python -m pip install -e ".[native,hydrology]"` for WhiteboxTools, or
supply `--whitebox-exe PATH` to a local executable. Validate the resulting
acyclic `parcel_down` graph against parcel geometry and a suitable DEM before
scientific use.
