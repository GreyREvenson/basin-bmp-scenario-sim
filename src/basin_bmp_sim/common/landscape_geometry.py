"""Canonical optional GIS preparation shared by physical and scientific workflows."""
from pathlib import Path

from basin_bmp_sim.common.io import list_geopackage_tables, read_geodataframe, read_geopackage_integer_ids


def reproject_geometry(gdf, target_crs):
    """Reproject a frame, using scalar coordinates for a single point.

    Some pyproj/NumPy combinations dispatch a one-element coordinate array
    through a deprecated scalar conversion. Points need no array conversion.
    Polygon and multi-feature transformations retain the GeoPandas path.
    """
    if gdf.crs is None:
        raise ValueError("Spatial inputs must declare a CRS")
    from pyproj import CRS, Transformer
    target = CRS.from_user_input(target_crs)
    if gdf.crs == target:
        return gdf.copy()
    if len(gdf) == 1:
        point = gdf.geometry.iloc[0]
        if point is not None and point.geom_type == "Point" and not point.is_empty:
            from shapely.geometry import Point
            import geopandas as gpd
            project = Transformer.from_crs(gdf.crs, target, always_xy=True)
            geometry = gpd.GeoSeries([Point(project.transform(*point.coords[0]))],
                                      index=gdf.index, name=gdf.geometry.name, crs=target)
            return gdf.set_geometry(geometry, crs=target)
    return gdf.to_crs(target)


def ensure_metric_crs(gdf, logger):
    """Return geometry in a projected CRS whose linear units are meters.

    Area/perimeter values are model inputs, so merely being projected is not
    sufficient: State Plane feet, for example, must not be interpreted as
    meters.  The model therefore establishes a metric analysis CRS once from
    the domain and transforms all other spatial inputs into that CRS.
    """
    if gdf.crs is None:
        raise ValueError("Spatial inputs must declare a CRS; a missing CRS cannot be safely inferred")

    crs = gdf.crs
    axis_info = list(getattr(crs, "axis_info", ()) or ())
    uses_meters = bool(
        crs.is_projected
        and axis_info
        and all(
            getattr(axis, "unit_conversion_factor", None) is not None
            and abs(float(axis.unit_conversion_factor) - 1.0) < 1e-12
            for axis in axis_info[:2]
        )
    )
    if uses_meters:
        return gdf

    est = gdf.estimate_utm_crs()
    if est is None:
        raise ValueError(f"Could not determine a metric analysis CRS from input CRS {crs}")
    logger.info(f"Reprojecting analysis geometry from {crs} to metric CRS: {est}")
    return reproject_geometry(gdf, est)


def read_domain(path: Path, logger):
    layer = "domain" if path.suffix.lower() == ".gpkg" and "domain" in list_geopackage_tables(path) else None
    domain = ensure_metric_crs(read_geodataframe(path, layer=layer), logger)
    return domain.rename(columns={c: c.lower() for c in domain.columns})


def prepare_parcel_geometry(parcels, domain):
    """Measure in the domain's metric CRS after the same polygon intersection."""
    import geopandas as gpd
    if parcels.crs is None:
        raise ValueError("Parcels layer must declare a CRS")
    result = gpd.overlay(parcels.to_crs(domain.crs), domain, how="intersection")
    result["area_m2"] = result.geometry.area
    result["perim_m"] = result.geometry.length
    result["area_ha"] = result["area_m2"] / 10000.0
    return result


def read_parcel_layer(parcels_path, layer, *, reader=read_geodataframe):
    """Load parcel features without substituting row positions for identifiers."""
    try:
        parcels = reader(
            parcels_path, layer=layer, fid_as_index=True
        )
    except TypeError:
        # Older GeoPandas/Fiona combinations may not accept ``fid_as_index``.
        parcels = reader(parcels_path, layer=layer)
    except Exception as exc:
        raise ValueError(
            f"Parcels GeoPackage must contain spatial layer '{layer}': {parcels_path}"
        ) from exc

    parcels = parcels.rename(columns={c: c.lower() for c in parcels.columns})
    if "pid" in parcels.columns:
        parcels = parcels.reset_index(drop=True)
    else:
        # In GeoPackage schema v3, ``pid`` is the layer's INTEGER PRIMARY KEY.
        # OGR/GDAL usually exposes that field as the feature ID rather than as a
        # normal attribute.  Prefer the FID index when the reader provides it.
        index_name = str(parcels.index.name or "").lower()
        if index_name in {"fid", "pid"}:
            feature_ids = parcels.index.to_numpy(copy=True)
            parcels = parcels.reset_index(drop=True)
            parcels.insert(0, "pid", feature_ids)
        else:
            # Some GeoPandas/Fiona versions ignore ``fid_as_index`` and return a
            # zero-based RangeIndex. Recover the real GeoPackage feature IDs
            # directly from SQLite instead of mistaking row numbers for parcel IDs.
            feature_ids = read_geopackage_integer_ids(
                parcels_path, layer, "pid"
            )
            if len(feature_ids) != len(parcels):
                raise ValueError(
                    "Could not recover parcel IDs from the GeoPackage: the number "
                    "of pid values does not match the number of parcel features"
                )
            parcels = parcels.reset_index(drop=True)
            parcels.insert(0, "pid", feature_ids)
    return parcels
