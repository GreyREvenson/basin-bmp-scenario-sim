"""Content-addressed scientific inputs and software for evaluation provenance.

The native loader defines explicit filesystem-valued YAML keys; do not try
heuristically to interpret arbitrary configuration strings as filenames. The
inventory covers each existing file at those keys, shapefile sidecars, the
bundled AFO default reference when used, and optional external-backend assets
explicitly declared by the operator. Outputs are intentionally excluded.
"""
from __future__ import annotations

from hashlib import sha256
from importlib import metadata, util
import platform
import sys
from pathlib import Path
from typing import Any

from basin_bmp_sim.common.io import read_config

_MANIFEST_VERSION = 1
_SHAPEFILE_SIDECARS = (".dbf", ".shx", ".prj", ".cpg", ".qpj")


def _file_content_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


_SQLITE_SUFFIXES = frozenset({".gpkg", ".sqlite", ".sqlite3", ".db"})


def sqlite_companions(path: Path) -> tuple[Path, ...]:
    """SQLite may store committed data outside the main database file."""
    if path.suffix.lower() not in _SQLITE_SUFFIXES:
        return ()
    return tuple(path.with_name(path.name + suffix)
                 for suffix in ("-wal", "-shm", "-journal"))


def _require_stable_database(path: Path) -> None:
    # A live WAL may contain committed rows not present in the hashed main file.
    # Do not hash volatile journal contents or modify the operator's database.
    for companion in sqlite_companions(path):
        if (not companion.name.endswith("-shm") and companion.exists()
                and companion.stat().st_size > 0):
            raise ValueError(f"Scientific database has an active WAL or journal: {companion}; "
                             "checkpoint and close database writers before running")


def _files_for_path(path: Path) -> tuple[Path, ...]:
    """Expand GeoPackage/CSV files, shapefile datasets, and directory inputs."""
    if path.is_file():
        paths = [path]
        if path.suffix.lower() == ".shp":
            # A shapefile's geometry, attributes and projection live in
            # separate files; a .shp hash alone would be insufficient.
            paths.extend(side for side in path.parent.iterdir()
                         if side.is_file() and side.stem.casefold() == path.stem.casefold()
                         and side.suffix.lower() in _SHAPEFILE_SIDECARS)
        return tuple(paths)
    if path.is_dir():
        files = tuple(sorted((item for item in path.rglob("*") if item.is_file()),
                             key=lambda item: item.as_posix()))
        if not files:
            raise ValueError(f"Scientific input directory is empty: {path}")
        return files
    raise FileNotFoundError(f"Scientific input file or directory does not exist: {path}")


def scientific_input_references(cfg: dict, base: Path,
                                additional_files: tuple[Path, ...] = ()) -> list[tuple[str, Path]]:
    """Compatibility entry point for bundled annual input discovery."""
    from basin_bmp_sim.config.annual.assets import scientific_input_references as discover
    return discover(cfg, base, additional_files)


def scientific_input_manifest(model_config: Path,
                              additional_files: tuple[Path, ...] = ()) -> dict[str, Any]:
    """Record content hashes of file-backed scientific inputs without sampling.

    Paths are absolute, so the inventory is independent of the caller's CWD.
    Identical paths used by multiple config keys are recorded once, with all
    referencing labels. Scientific input contents (not mtimes) determine
    the run fingerprint. The YAML's own SHA is handled by the caller.
    """
    model_config = model_config.resolve()
    from basin_bmp_sim.config.settings import normalize_config
    references = scientific_input_references(normalize_config(read_config(model_config)), model_config.parent,
                                             additional_files)
    labels_by_path: dict[Path, set[str]] = {}
    for label, source in references:
        for data_file in _files_for_path(source):
            resolved = data_file.resolve()
            _require_stable_database(resolved)
            labels_by_path.setdefault(resolved, set()).add(label)
    inventory = [
        {"path": str(path), "labels": sorted(labels),
         "size_bytes": path.stat().st_size, "sha256": _file_content_sha256(path)}
        for path, labels in sorted(labels_by_path.items(), key=lambda pair: str(pair[0]))
    ]
    return {"schema_version": _MANIFEST_VERSION, "files": inventory}


# Record versions of the numerical, geospatial, input and execution stack.
# Missing optional distributions are explicitly represented, not silently omitted.
_RUNTIME_DISTRIBUTIONS = (
    "basin-bmp-sim", "numpy", "pandas", "joblib", "geopandas", "shapely",
    "pyproj", "pyyaml", "pyarrow", "python-calamine", "pyogrio", "fiona",
    "rasterio", "requests", "bmipy",
)


def external_factory_source(external_factory: str | None) -> Path | None:
    """Resolve the selected factory module file without importing the factory."""
    if external_factory is None:
        return None
    name = external_factory.split(":", 1)[0]
    module = sys.modules.get(name)
    origin = getattr(module, "__file__", None)
    if module is None:
        try:
            spec = util.find_spec(name)
        except (ImportError, AttributeError, ValueError):
            # The ordinary backend loader reports unavailable factories.
            return None
        origin = spec.origin if spec is not None else None
    source = Path(origin).resolve() if origin else None
    return source if source is not None and source.is_file() else None


def scientific_software_manifest(external_factory: str | None = None) -> dict[str, Any]:
    """Content-address installed framework source/data, plus runtime versions.

    This detects dirty working-tree edits as well as released code changes.
    External factory files are hashed when discoverable; operators must declare
    additional plugin modules, assets and environment constraints separately.
    """
    package = Path(__file__).resolve().parents[1]
    files = {p.relative_to(package).as_posix(): _file_content_sha256(p)
             for p in sorted(package.rglob("*"))
             if p.is_file() and p.suffix in {".py", ".json", ".csv"}}
    versions = {}
    for name in _RUNTIME_DISTRIBUTIONS:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    external = None
    if external_factory is not None:
        source = external_factory_source(external_factory)
        external = {"factory": external_factory,
                    "path": str(source) if source is not None else None,
                    "sha256": _file_content_sha256(source) if source is not None else None}
    return {"framework_files": files, "distributions": versions,
            "python": platform.python_version(), "implementation": platform.python_implementation(),
            "platform": platform.system(), "machine": platform.machine(),
            "external_factory_source": external}


# One bundled integration, with a temporary non-BMI factory alias. Keeping
# these names together avoids importing executable plugins during discovery.
ANNUAL_EVALUATOR = "basin_bmp_sim.science.annual.evaluator:create_evaluator"
ANNUAL_EVALUATOR_ALIASES = frozenset({
    ANNUAL_EVALUATOR,
    "basin_bmp_sim.interfaces.annual_inventory_evaluator:create_evaluator",
})


def evaluation_input_paths(config, base):
    """Resolve explicit assets and discover bundled annual dependencies.

    External evaluators declare their assets explicitly. Discovery never imports
    an arbitrary factory. Both canonical and compatibility annual factory paths
    use the same native input preparation function before scientific execution.
    """
    from basin_bmp_sim.common.validation import text
    inputs = config.get('input_files', {})
    if not isinstance(inputs, dict):
        raise ValueError('input_files must be a mapping')
    assets = {text(k, 'asset label'): (base / text(v, 'asset path')).resolve(strict=True)
              for k, v in inputs.items()}
    if config['factory'] in ANNUAL_EVALUATOR_ALIASES:
        from basin_bmp_sim.config.annual.assets import discover_evaluation_assets
        return discover_evaluation_assets(assets)
    return assets
