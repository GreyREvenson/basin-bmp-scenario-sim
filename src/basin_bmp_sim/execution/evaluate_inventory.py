"""Evaluate a completed BMP inventory ensemble with a user-selected model."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
from importlib import import_module
from pathlib import Path
import re
import sys

import yaml

from basin_bmp_sim.analysis.inventory_summary import summarize_evaluations
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import decode_json, write_json
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.execution.input_provenance import (
    _file_content_sha256, _files_for_path, _require_stable_database,
    scientific_software_manifest, external_factory_source, sqlite_companions,
)
from basin_bmp_sim.interfaces.inventory_evaluation import (
    EVALUATION_SCHEMA_VERSION, EVALUATION_SEED_POLICY, evaluate_inventory,
    fields, integer, parse_metrics, text,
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


def _inventory_source(root):
    raw = (root / "run_manifest.json").read_bytes()
    manifest = decode_json(raw)
    if (not isinstance(manifest, dict) or manifest.get("kind") != "bmp_inventory_ensemble"
            or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1
            or manifest.get("status") != "complete"):
        raise ValueError("Expected complete physical BMP inventory ensemble v1")
    n = integer(manifest.get("requested_realizations"), "requested_realizations", 1)
    if integer(manifest.get("completed_realizations"), "completed_realizations", 1) != n:
        raise ValueError("Inventory ensemble realization count mismatch")
    hashes = manifest.get("inventory_sha256")
    names = {f"inventory_{i}.json" for i in range(1, n + 1)}
    if not isinstance(hashes, dict) or set(hashes) != names or any(
            not isinstance(v, str) or not re.fullmatch(r"[0-9a-f]{64}", v) for v in hashes.values()):
        raise ValueError("Inventory manifest must contain all inventory SHA-256 hashes; regenerate with the current generator")
    if {p.name for p in root.glob("inventory_*.json")} != names:
        raise ValueError("Inventory file set does not match manifest")
    if _file_content_sha256(root / "strategy.yaml") != manifest.get("strategy_sha256"):
        raise ValueError("Inventory strategy hash mismatch")
    for name, digest in hashes.items():
        if _file_content_sha256(root / name) != digest:
            raise ValueError(f"Inventory hash mismatch: {name}")
    return n, hashes, _digest(raw)


def evaluate_ensemble(config_path: str | Path, inventory_dir: str | Path, output_dir: str | Path) -> Path:
    """Run a trusted evaluator factory once and evaluate inventories in ID order.

    The factory receives (parameters, input_files) and returns a callable
    (inventory, rng). Only explicitly declared assets and discoverable factory
    source are fingerprinted; plugins must declare other scientific dependencies.
    """
    source = Path(config_path).resolve(strict=True)
    raw = source.read_bytes()
    config = yaml.load(raw.decode("utf-8-sig"), Loader=_UniqueConfigLoader)
    fields(config, {"schema_version", "evaluation_base_seed", "factory", "metrics"},
           {"parameters", "input_files"}, "evaluation configuration")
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
    assets = {text(k, "asset label"): (source.parent / text(v, "asset path")).resolve(strict=True)
              for k, v in inputs.items()}
    root, out = Path(inventory_dir).resolve(strict=True), Path(output_dir).resolve()
    # Check the output before loading any executable user model.
    protected = [source, root, Path(__file__).resolve().parents[1], *assets.values(),
                 *(p for path in assets.values() for p in sqlite_companions(path))]
    validate_output_paths([out], protected)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("Evaluation output directory must be new or empty")
    n, hashes, inventory_manifest_hash = _inventory_source(root)
    asset_snapshot = _snapshot_assets(assets)
    module, name = factory_name.split(":")
    factory_source = external_factory_source(factory_name)
    validate_output_paths([out], [factory_source, *(Path(f["path"]) for rows in asset_snapshot.values() for f in rows)])
    software = scientific_software_manifest(factory_name)
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "run_manifest.json"
    manifest = {"schema_version": EVALUATION_SCHEMA_VERSION, "kind": "bmp_inventory_evaluation_ensemble",
                "status": "incomplete", "requested_realizations": n,
                "inventory_dir": str(root), "inventory_manifest_sha256": inventory_manifest_hash,
                "evaluation_config_sha256": _digest(raw), "evaluation_base_seed": seed,
                "seed_policy": EVALUATION_SEED_POLICY, "factory": factory_name,
                "metrics": [asdict(m) for m in metrics], "input_files": asset_snapshot, "software": software}
    write_json(manifest_path, manifest)
    with (out / "evaluation.yaml").open("xb") as stream:
        stream.write(raw)
    factory = getattr(import_module(module), name, None)
    if not callable(factory):
        raise ValueError(f"Evaluator factory is not callable: {factory_name}")
    evaluator = factory(parameters, assets.copy())
    if not callable(evaluator):
        raise ValueError("Evaluator factory must return a callable")
    results, result_hashes = [], {}
    for i in range(1, n + 1):
        filename = f"inventory_{i}.json"
        data = (root / filename).read_bytes()
        if _digest(data) != hashes[filename]:
            raise ValueError(f"Inventory changed during evaluation: {filename}")
        inventory = decode_json(data)
        if not isinstance(inventory, dict) or inventory.get("realization_id") != i:
            raise ValueError(f"Inventory realization ID mismatch: {filename}")
        result = evaluate_inventory(inventory, evaluator, metrics, seed)
        result["inventory_sha256"] = hashes[filename]
        path = out / f"evaluation_{i}.json"
        write_json(path, result)
        result_hashes[path.name] = _file_content_sha256(path)
        results.append(result)
    summary = summarize_evaluations(results, metrics)
    summary["metrics_schema"] = manifest["metrics"]
    write_json(out / "summary.json", summary)
    summary_hash = _file_content_sha256(out / "summary.json")
    if (_inventory_source(root) != (n, hashes, inventory_manifest_hash)
            or _file_content_sha256(source) != _digest(raw)
            or _snapshot_assets(assets) != asset_snapshot
            or scientific_software_manifest(factory_name) != software):
        raise ValueError("Evaluation inputs or software changed during execution")
    if (_file_content_sha256(out / "evaluation.yaml") != _digest(raw)
            or {p.name for p in out.glob("evaluation_*.json")} != set(result_hashes)
            or any(_file_content_sha256(out / name) != digest for name, digest in result_hashes.items())
            or _file_content_sha256(out / "summary.json") != summary_hash):
        raise ValueError("Exported evaluation files changed during execution")
    manifest.update(status="complete", completed_realizations=n, evaluation_sha256=result_hashes,
                    summary_sha256=summary_hash)
    temp = out / "run_manifest.json.tmp"
    write_json(temp, manifest)
    temp.replace(manifest_path)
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
