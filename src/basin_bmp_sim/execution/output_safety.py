"""Preflight path checks and fresh native run directories.

No automatic deletion of previous output is performed. Paths are resolved before
comparison, including symlinks and Windows case-insensitive path semantics.
"""
from __future__ import annotations

import json
from pathlib import Path

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.execution.input_provenance import (
    scientific_input_references, _files_for_path, external_factory_source, sqlite_companions,
)
from basin_bmp_sim.domain.constants import CFG_OUTPUTS
from basin_bmp_sim.interfaces.component_bootstrap import ComponentStartup


def _resolved(path) -> Path:
    return Path(path).expanduser().resolve()


def _overlap(a: Path, b: Path) -> bool:
    if a == b or a in b.parents or b in a.parents:
        return True
    return a.exists() and b.exists() and a.samefile(b)


def validate_output_paths(outputs, inputs) -> None:
    """Reject output/output or output/input overlap, including directory roots."""
    destinations = [_resolved(p) for p in outputs if p is not None]
    protected = [_resolved(p) for p in inputs if p is not None]
    for index, path in enumerate(destinations):
        for other in protected + destinations[:index]:
            if _overlap(path, other):
                raise ValueError(f"Output paths must not overwrite or overlap inputs or other outputs: {path} and {other}")


def _input_paths(cfg, base, extra=()):
    paths = []
    for _, path in scientific_input_references(cfg, base, extra):
        paths.append(path)
        # Protect SQLite companion names even if not present at preflight.
        paths.extend(sqlite_companions(path))
        # Protect shapefile sidecars too. Directory roots already protect
        # descendants, so do not recursively scan large data directories here.
        if path.is_file() and path.suffix.lower() == ".shp":
            paths.extend(_files_for_path(path))
    return paths


def validate_backend_outputs(selection, outputs, *, extra_inputs=()) -> None:
    """Protect startup, scientific inputs, replays, and checkpoint storage."""
    root = ComponentStartup.read(selection.component_manifest)
    plan = selection.ensemble
    cfg = read_config(root.model_config)
    protected = [selection.source_file, selection.component_manifest, root.model_config,
                 root.replay_file, *extra_inputs, Path(__file__).resolve().parents[1],
                 external_factory_source(selection.external_factory),
                 *_input_paths(cfg, root.model_config.parent,
                               plan.additional_input_files if plan else ())]
    # The entire checkpoint directory is an output namespace. Neither result
    # files nor scientific inputs may live in it (or contain it).
    destinations = list(outputs)
    if plan is not None and plan.checkpoint_dir is not None:
        destinations.append(plan.checkpoint_dir)
    validate_output_paths(destinations, protected)
    for path in outputs:
        if path is not None and _resolved(path).is_dir():
            raise ValueError(f"Result destination must be a file, not a directory: {path}")


def validate_native_output(cfg, *, config_path=None, replay_dir=None, allow_driver_log=False) -> Path:
    """Require a new/empty output directory, separate from all known inputs."""
    directory = _resolved(cfg[CFG_OUTPUTS])
    base = _resolved(config_path).parent if config_path is not None else Path.cwd()
    validate_output_paths([directory], [config_path, replay_dir, Path(__file__).resolve().parents[1],
                                        *_input_paths(cfg, base)])
    if directory.exists():
        if not directory.is_dir():
            raise ValueError(f"Native output path must be a directory: {directory}")
        for entry in directory.iterdir():
            if (allow_driver_log and entry.name == "log.txt" and entry.is_file()
                    and not entry.is_symlink()):
                continue
            raise ValueError(f"Native output directory is not empty; choose a new directory: {directory}")
    return directory


NATIVE_RUN_MANIFEST = "run_manifest.json"


def reserve_native_output(cfg, *, n_scenarios: int, replay_dir=None) -> Path:
    """Claim the directory before workers write, including for direct Model calls.

    The driver logger may already have created log.txt. An exclusive manifest
    creation prevents a second driver from claiming the same directory.
    """
    directory = validate_native_output(cfg, replay_dir=replay_dir, allow_driver_log=True)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / NATIVE_RUN_MANIFEST).open("x", encoding="utf-8") as stream:
        json.dump({"schema_version": 1, "status": "incomplete",
                   "requested_scenarios": n_scenarios}, stream, indent=2)
        stream.write("\n")
    return directory


def finish_native_output(directory: Path, *, requested: int, completed: int) -> None:
    """Publish the simulation file inventory after successful output collection."""
    from basin_bmp_sim.execution.ensemble_checkpoints import _atomic_json
    files = sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*")
                   if p.is_file() and p != directory / NATIVE_RUN_MANIFEST)
    _atomic_json(directory / NATIVE_RUN_MANIFEST, {
        "schema_version": 1, "status": "complete" if completed == requested else "partial",
        "requested_scenarios": requested, "completed_scenarios": completed, "files": files,
    })
