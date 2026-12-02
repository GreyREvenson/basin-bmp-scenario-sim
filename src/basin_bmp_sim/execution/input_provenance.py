"""Content-addressed scientific-input inventory for BMI ensemble checkpoints.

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
from typing import Any, Iterable

from basin_bmp_sim.domain.constants import CONFIG_PATH_KEYS, LOAD_GENERATION_PATH_KEYS
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.utils import ci_get

_MANIFEST_VERSION = 1
_INPUT_PATH_KEYS = tuple(key for key in CONFIG_PATH_KEYS if key != "outputs")
_SHAPEFILE_SIDECARS = (".dbf", ".shx", ".prj", ".cpg", ".qpj")


def _path_values(value: Any, label: str) -> Iterable[tuple[str, str]]:
    """Yield scalar/list native path references; inline mappings are not files."""
    if isinstance(value, (str, Path)):
        if not str(value).strip():
            raise ValueError(f"Scientific input {label} has a blank path")
        yield label, str(value)
    elif isinstance(value, (tuple, list)):
        for index, item in enumerate(value):
            yield from _path_values(item, f"{label}[{index}]")
    elif value is not None and not isinstance(value, dict):
        raise ValueError(f"Scientific input {label} has an unsupported path value")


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
    """Identify file and directory roots without reading or hashing their contents."""
    references: list[tuple[str, Path]] = []
    for key in _INPUT_PATH_KEYS:
        for label, raw in _path_values(ci_get(cfg, key), key):
            references.append((label, (base / Path(raw).expanduser()).resolve()))
    generation = ci_get(cfg, "load_generation")
    if isinstance(generation, dict):
        for key in LOAD_GENERATION_PATH_KEYS:
            for label, raw in _path_values(ci_get(generation, key), f"load_generation.{key}"):
                references.append((label, (base / Path(raw).expanduser()).resolve()))
    manure = ci_get(cfg, "manure_loading")
    if isinstance(manure, dict):
        for label, raw in _path_values(ci_get(manure, "excretion_factors"),
                                       "manure_loading.excretion_factors"):
            references.append((label, (base / Path(raw).expanduser()).resolve()))
        if (ci_get(cfg, "animal_operations") is not None and
                str(ci_get(manure, "method") or "concentration_increment").lower() == "mass_based" and
                ci_get(manure, "excretion_factors") is None):
            from basin_bmp_sim.science.afo import excretion
            references.append(("bundled_afo_excretion_factors",
                               Path(excretion.__file__).resolve().parents[2] / "data" / "afo" /
                               "manure_excretion_reference.csv"))
    for index, path in enumerate(additional_files):
        references.append((f"additional_files[{index}]", path.resolve()))

    return references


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


ANNUAL_EVALUATOR = "basin_bmp_sim.interfaces.annual_inventory_evaluator:create_evaluator"

def evaluation_input_paths(config, base):
    """Resolve explicit assets and discover the bundled formulation's dependencies.

    External evaluators still declare their assets explicitly. Do not import a
    user factory merely to discover files. The formulation YAML itself is always
    fingerprinted along with the discovered files.
    """
    from basin_bmp_sim.common.validation import text
    inputs = config.get('input_files', {})
    if not isinstance(inputs, dict):
        raise ValueError('input_files must be a mapping')
    assets = {text(k, 'asset label'): (base / text(v, 'asset path')).resolve(strict=True)
              for k, v in inputs.items()}
    if config['factory'] == ANNUAL_EVALUATOR:
        from basin_bmp_sim.config.settings import scientific_config
        if 'model_config' not in assets:
            raise ValueError('Annual evaluator requires input_files.model_config (formulation YAML)')
        source = assets['model_config']
        cfg = scientific_config(read_config(source))
        for label, path in scientific_input_references(cfg, source.parent):
            if label == 'bundled_afo_excretion_factors':
                continue  # covered by the software fingerprint
            path = path.resolve(strict=True)
            if any(path == a or (a.is_dir() and path.is_relative_to(a)) for a in assets.values()):
                continue
            # Avoid overwriting an explicitly declared asset with the same label.
            key = label if label not in assets else 'discovered:' + label
            if key in assets:
                raise ValueError(f'Conflicting scientific input label {key}')
            assets[key] = path
    return assets
