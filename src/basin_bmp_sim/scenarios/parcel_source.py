"""Read a physical strategy's parcel domain from a GeoPackage.

Attribute-only ingestion uses SQLite from the standard library. Geometry
measurement is optional and imports GIS libraries only when requested.
"""
from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

from basin_bmp_sim.common.validation import fields, integer, list_value, text
from basin_bmp_sim.domain.parcel_graph import pid_sort_key


def _pid(value):
    return str(value) if type(value) is int else text(value, "parcel pid")


def parcel_source_path(config: dict, base: Path) -> Path | None:
    """Resolve the explicitly declared source relative to its strategy file."""
    if not isinstance(config, dict):
        raise ValueError("Standalone strategy must be a mapping")
    if "parcel_source" not in config:
        return None
    if "parcels" in config:
        raise ValueError("Specify exactly one of parcels or parcel_source")
    source = fields(config["parcel_source"], {"path"},
                    {"parcel_table", "geometry_crs", "eligibility_table", "default_eligible_cps",
                     "weight_table", "downstream_table"}, "parcel_source")
    if ("eligibility_table" in source) == ("default_eligible_cps" in source):
        raise ValueError("parcel_source requires exactly one of eligibility_table or default_eligible_cps")
    path = (base / Path(text(source["path"], "parcel_source.path")).expanduser()).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != ".gpkg":
        raise ValueError("parcel_source.path must be a GeoPackage file (.gpkg)")
    return path


def _quote(name):
    return '"' + name.replace('"', '""') + '"'


def _table_rows(conn, table, columns):
    """Select only named attributes; do not load geometry blobs or scientific fields."""
    table = text(table, "GeoPackage table name")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
        raise ValueError(f"GeoPackage table not found: {table}")
    info = conn.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
    missing = set(columns) - {row[1] for row in info}
    if missing:
        raise ValueError(f"GeoPackage table {table}: missing columns {sorted(missing)}")
    return conn.execute(f"SELECT {', '.join(map(_quote, columns))} FROM {_quote(table)}").fetchall(), info


def _measure_geometry(path, layer, target_crs, info):
    try:
        import fiona
        from pyproj import CRS, Transformer
        from shapely.geometry import shape
        from shapely import transform
    except ImportError as exc:
        raise ValueError("Geometry-derived dimensions require Fiona, Shapely >= 2.1 and pyproj; install .[native] or these GIS packages") from exc
    try:
        crs = CRS.from_user_input(target_crs)
        if not crs.is_projected or len(crs.axis_info) != 2 or any(
                axis.unit_conversion_factor != 1.0 for axis in crs.axis_info):
            raise ValueError("geometry_crs must be a two-dimensional projected CRS with metre units")
        # A GeoPackage integer primary key is the feature ID, not necessarily
        # included among feature properties. Never substitute row position.
        pid_is_fid = any(row[1] == "pid" and row[2].upper() == "INTEGER" and row[5] == 1
                         for row in info) and sum(bool(row[5]) for row in info) == 1
        dimensions = {}
        with fiona.open(str(path), layer=layer) as collection:
            if not collection.crs:
                raise ValueError("Parcel geometries must declare a CRS")
            project = Transformer.from_crs(collection.crs, crs, always_xy=True).transform
            for feature in collection:
                props = feature.properties
                if "pid" in props:
                    pid = _pid(props["pid"])
                elif pid_is_fid:
                    pid = _pid(feature.id)
                else:
                    raise ValueError("Cannot identify parcel geometry by pid")
                if pid in dimensions:
                    raise ValueError(f"Duplicate geometry pid {pid}")
                if feature.geometry is None:
                    raise ValueError(f"Parcel {pid}: missing geometry")
                geom = shape(feature.geometry)
                if geom.geom_type not in ("Polygon", "MultiPolygon") or geom.is_empty or not geom.is_valid:
                    raise ValueError(f"Parcel {pid}: expected valid nonempty polygon geometry")
                geom = transform(geom, project, interleaved=False)
                if geom.is_empty or not geom.is_valid:
                    raise ValueError(f"Parcel {pid}: invalid projected geometry")
                dimensions[pid] = (float(geom.area / 10000), float(geom.length))
        return dimensions
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Cannot measure GeoPackage parcel geometry: {exc}") from exc


def resolve_parcel_source(config: dict, base: Path) -> dict:
    """Return an ordinary inline strategy with canonical, PID-sorted parcels.

    No database modifications, clipping, inferred eligibility, or pollutant
    data loading. The CLI handles source fingerprints and output protection.
    """
    path = parcel_source_path(config, base)
    if path is None:
        return config
    source = config["parcel_source"]
    layer = source.get("parcel_table", "parcels")
    measure = "geometry_crs" in source
    columns = ("pid",) if measure else ("pid", "area_ha", "perim_m")
    parcels = {}
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
            conn.execute("BEGIN")
            _table_rows(conn, "gpkg_contents", ("table_name", "data_type"))
            rows, info = _table_rows(conn, layer, columns)
            for row in rows:
                pid = _pid(row[0])
                if pid in parcels:
                    raise ValueError(f"Duplicate parcel ID {pid}")
                parcels[pid] = {"pid": pid, "weight": 1.0, "eligible_cps": []}
                if not measure:
                    parcels[pid].update(area_ha=row[1], perim_m=row[2])
            if not parcels:
                raise ValueError("GeoPackage parcel table must not be empty")

            def known(raw, table):
                pid = _pid(raw)
                if pid not in parcels:
                    raise ValueError(f"{table}: unknown parcel pid {pid}")
                return pid

            if "default_eligible_cps" in source:
                codes = list_value(source["default_eligible_cps"], "default_eligible_cps")
                for row in parcels.values():
                    row["eligible_cps"] = list(codes)
            else:
                table = source["eligibility_table"]
                pairs = set()
                for raw_pid, cps in _table_rows(conn, table, ("pid", "cps"))[0]:
                    pid = known(raw_pid, table)
                    cps = integer(cps, "eligibility cps", 1)
                    if (pid, cps) in pairs:
                        raise ValueError(f"{table}: duplicate eligibility pair {pid}, {cps}")
                    pairs.add((pid, cps))
                    parcels[pid]["eligible_cps"].append(cps)
                for row in parcels.values():
                    row["eligible_cps"].sort()
            if "weight_table" in source:
                table = source["weight_table"]
                seen = set()
                for raw_pid, weight in _table_rows(conn, table, ("pid", "value"))[0]:
                    pid = known(raw_pid, table)
                    if pid in seen:
                        raise ValueError(f"{table}: duplicate weight for {pid}")
                    seen.add(pid)
                    parcels[pid]["weight"] = weight
                if seen != parcels.keys():
                    raise ValueError(f"{table}: requires one weight per parcel")
            if "downstream_table" in source:
                table = source["downstream_table"]
                seen = set()
                for row in parcels.values():
                    row["downstream_pid"] = None
                for raw_pid, raw_down in _table_rows(conn, table, ("pid", "pid_down"))[0]:
                    pid = known(raw_pid, table)
                    if pid in seen:
                        raise ValueError(f"{table}: duplicate downstream link for {pid}")
                    seen.add(pid)
                    parcels[pid]["downstream_pid"] = None if raw_down is None else known(raw_down, table)
            if measure:
                dimensions = _measure_geometry(path, layer, text(source["geometry_crs"], "geometry_crs"), info)
                if dimensions.keys() != parcels.keys():
                    raise ValueError("Geometry and attribute parcel IDs do not match")
                for pid, (area, perimeter) in dimensions.items():
                    parcels[pid].update(area_ha=area, perim_m=perimeter)
    except sqlite3.Error as exc:
        raise ValueError(f"Cannot read GeoPackage {path}: {exc}") from exc
    return {**{key: val for key, val in config.items() if key != "parcel_source"},
            "parcels": [parcels[pid] for pid in sorted(parcels, key=pid_sort_key)]}
