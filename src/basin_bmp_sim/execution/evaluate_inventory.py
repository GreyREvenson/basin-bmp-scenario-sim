"""Evaluate a completed BMP inventory ensemble with a user-selected model."""
from __future__ import annotations

import argparse
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import re
import sys

import yaml

from basin_bmp_sim.analysis import trajectories
from basin_bmp_sim.analysis.inventory_summary import summarize_evaluations
from basin_bmp_sim.analysis.uncertainty_experiment import parse_targets, summarize_experiment, summarize_targets
from basin_bmp_sim.interfaces.uncertainty import (
    EXPERIMENT_SEED_POLICY, draw_parameter_set, experiment_evaluation_seed, parse_experiment,
)
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import decode_json, write_json
from basin_bmp_sim.common.paths import replace_with_windows_retry, validate_output_paths
from basin_bmp_sim.execution.input_provenance import (
    _file_content_sha256, _files_for_path, _require_stable_database,
    scientific_software_manifest, external_factory_source, sqlite_companions, evaluation_input_paths,
)
from basin_bmp_sim.common.validation import fields, integer, text
from basin_bmp_sim.execution.inventory_artifacts import inventory_source
from basin_bmp_sim.interfaces.inventory_evaluation import (
    EVALUATION_SCHEMA_VERSION, EVALUATION_SEED_POLICY, evaluate_inventory,
    parse_metrics, validate_evaluator_metrics,
)


def _digest(raw):
    return sha256(raw).hexdigest()


def _snapshot_assets(assets):
    result = {}
    for label, path in assets.items():
        files = []
        for file in _files_for_path(path):
            file = file.resolve()
            _require_stable_database(file)
            files.append({"path": str(file), "sha256": _file_content_sha256(file)})
        result[label] = sorted(files, key=lambda x: x["path"])
    return result



def evaluate_ensemble(config_path: str | Path, inventory_dir: str | Path, output_dir: str | Path) -> Path:
    """Run a trusted evaluator factory per parameter set, then evaluate in ID order.

    The factory receives (parameters, input_files) and returns a callable
    (inventory, rng). The bundled formulation discovers its file dependencies; external plugins
    must explicitly declare their scientific dependencies.
    """
    source = Path(config_path).resolve(strict=True)
    raw = source.read_bytes()
    config = yaml.load(raw.decode("utf-8-sig"), Loader=_UniqueConfigLoader)
    fields(config, {"schema_version", "evaluation_base_seed", "factory", "metrics"},
           {"parameters", "input_files", "experiment", "targets", "trajectory"}, "evaluation configuration")
    if integer(config["schema_version"], "schema_version") != EVALUATION_SCHEMA_VERSION:
        raise ValueError("Unsupported evaluation configuration schema")
    seed = integer(config["evaluation_base_seed"], "evaluation_base_seed", high=2**64-1)
    metrics = parse_metrics(config["metrics"])
    factory_name = text(config["factory"], "factory")
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*", factory_name):
        raise ValueError("factory must be an importable module:callable")
    parameters, inputs = config.get("parameters", {}), config.get("input_files", {})
    if not isinstance(parameters, dict) or not isinstance(inputs, dict):
        raise ValueError("parameters and input_files must be mappings")
    experiment = parse_experiment(config["experiment"], parameters) if "experiment" in config else None
    targets = parse_targets(config.get("targets", []), metrics)
    trajectory_config = trajectories.parse_trajectory(config.get("trajectory"), metrics, targets)
    trajectory_state = {}
    assets = evaluation_input_paths(config, source.parent)
    root, out = Path(inventory_dir).resolve(strict=True), Path(output_dir).resolve()
    # Check the output before loading any executable user model.
    protected = [source, root, Path(__file__).resolve().parents[1], *assets.values(),
                 *(p for path in assets.values() for p in sqlite_companions(path))]
    validate_output_paths([out], protected)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("Evaluation output directory must be new or empty")
    n, hashes, inventory_manifest_hash = inventory_source(root)
    ids = experiment.inventory_ids if experiment and experiment.inventory_ids is not None else tuple(range(1, n + 1))
    if max(ids) > n:
        raise ValueError("Requested inventory_id does not exist in inventory ensemble")
    parameter_sets = experiment.parameter_sets if experiment else 1
    replicates = experiment.replicates if experiment else 1
    # Draw and validate all configured outer parameters before reserving output.
    draws = {o: draw_parameter_set(experiment, seed, o) if experiment else {}
             for o in range(1, parameter_sets + 1)}
    asset_snapshot = _snapshot_assets(assets)
    if evaluation_input_paths(config, source.parent) != assets:
        raise ValueError("Scientific input references changed during preparation")
    module, name = factory_name.split(":")
    factory_source = external_factory_source(factory_name)
    validate_output_paths([out], [factory_source, *(Path(f["path"]) for rows in asset_snapshot.values() for f in rows)])
    software = scientific_software_manifest(factory_name)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "run_manifest.json"
    manifest = {"schema_version": EVALUATION_SCHEMA_VERSION, "kind": "bmp_inventory_evaluation_ensemble",
                "status": "incomplete", "requested_realizations": len(ids),
                "inventory_dir": str(root), "inventory_manifest_sha256": inventory_manifest_hash,
                "evaluation_config_sha256": _digest(raw), "evaluation_base_seed": seed,
                "seed_policy": EVALUATION_SEED_POLICY, "factory": factory_name,
                "metrics": [asdict(m) for m in metrics], "input_files": asset_snapshot, "software": software}
    if experiment:
        manifest.update(experiment={"design": asdict(experiment), "inventory_ids": list(ids),
                                    "sampled_parameters": {str(o): v for o, v in draws.items()}},
                        seed_policy=EXPERIMENT_SEED_POLICY,
                        requested_evaluations=len(ids)*parameter_sets*replicates)
    if targets:
        manifest["targets"] = targets
    write_json(manifest_path, manifest)
    with (out / "evaluation.yaml").open("xb") as stream:
        stream.write(raw)
    factory = getattr(import_module(module), name, None)
    if not callable(factory):
        raise ValueError(f"Evaluator factory is not callable: {factory_name}")
    results, result_hashes = [], {}
    for o in range(1, parameter_sets + 1):
        evaluator = factory(deepcopy({**parameters, **draws[o]}), assets.copy())
        if not callable(evaluator):
            raise ValueError("Evaluator factory must return a callable")
        validate_evaluator_metrics(evaluator, metrics)
        policy = getattr(evaluator, "rng_policy", None)
        if policy is not None:
            if not isinstance(policy, str) or not policy:
                raise ValueError("Evaluator rng_policy must be a nonempty string")
            if o == 1:
                manifest["evaluator_rng_policy"] = policy
        if manifest.get("evaluator_rng_policy") != policy:
            raise ValueError("Evaluator RNG policy changed across parameter sets")
        for i in ids:
            filename = f"inventory_{i}.json"
            data = (root / filename).read_bytes()
            if _digest(data) != hashes[filename]:
                raise ValueError(f"Inventory changed during evaluation: {filename}")
            inventory = decode_json(data)
            if not isinstance(inventory, dict) or inventory.get("realization_id") != i:
                raise ValueError(f"Inventory realization ID mismatch: {filename}")
            for r in range(1, replicates + 1):
                if experiment:
                    result = evaluate_inventory(inventory, evaluator, metrics, seed,
                                                seed_override=experiment_evaluation_seed(seed, o, i, r),
                                                attributed_impacts=trajectory_config is not None)
                    result.update(parameter_set_id=o, replicate_id=r)
                    path = out / f"evaluation_{i}_{o}_{r}.json"
                else:
                    result = evaluate_inventory(inventory, evaluator, metrics, seed,
                                                attributed_impacts=trajectory_config is not None)
                    path = out / f"evaluation_{i}.json"
                trajectories.update(trajectory_state, trajectory_config, inventory, result, targets)
                result["inventory_sha256"] = hashes[filename]
                write_json(path, result)
                result_hashes[path.name] = _file_content_sha256(path)
                results.append(result)
    if experiment:
        summary = summarize_experiment(results, metrics, ids, parameter_sets, replicates, targets)
    else:
        summary = summarize_evaluations(results, metrics)
        if targets:
            summary["targets"] = summarize_targets(results, targets)
    if trajectory_config is not None:
        summary["trajectories"] = trajectories.report(trajectory_state, trajectory_config, targets)
    summary["metrics_schema"] = manifest["metrics"]
    write_json(out / "summary.json", summary)
    summary_hash = _file_content_sha256(out / "summary.json")
    if (inventory_source(root) != (n, hashes, inventory_manifest_hash)
            or _file_content_sha256(source) != _digest(raw)
            or evaluation_input_paths(config, source.parent) != assets
            or _snapshot_assets(assets) != asset_snapshot
            or scientific_software_manifest(factory_name) != software):
        raise ValueError("Evaluation inputs or software changed during execution")
    if (_file_content_sha256(out / "evaluation.yaml") != _digest(raw)
            or {p.name for p in out.glob("evaluation_*.json")} != set(result_hashes)
            or any(_file_content_sha256(out / name) != digest for name, digest in result_hashes.items())
            or _file_content_sha256(out / "summary.json") != summary_hash):
        raise ValueError("Exported evaluation files changed during execution")
    if experiment:
        manifest["completed_evaluations"] = len(results)
    manifest.update(status="complete", completed_realizations=len(ids), evaluation_sha256=result_hashes,
                    summary_sha256=summary_hash)
    temp = out / "run_manifest.json.tmp"
    write_json(temp, manifest)
    replace_with_windows_retry(temp, manifest_path)
    return manifest_path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configuration", help="Evaluation YAML (trusted Python factory)")
    parser.add_argument("inventory_dir", help="Complete standalone inventory directory")
    parser.add_argument("output_dir", help="New or empty output directory")
    args = parser.parse_args(argv)
    try:
        manifest = evaluate_ensemble(args.configuration, args.inventory_dir, args.output_dir)
    except (OSError, ValueError, ImportError, yaml.YAMLError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
