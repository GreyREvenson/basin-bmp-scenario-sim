"""File-based CLI for standalone BMP inventory generation."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys

import yaml

from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import write_json
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.execution.input_provenance import _file_content_sha256, scientific_software_manifest
from basin_bmp_sim.scenarios.standalone import StandaloneStrategy, SEED_POLICY
from basin_bmp_sim.domain.inventory import INVENTORY_SCHEMA_VERSION


def generate_inventories(strategy_path: str | Path, output_dir: str | Path) -> Path:
    """Validate a strategy and stream inventories to a fresh output directory."""
    source = Path(strategy_path).resolve(strict=True)
    raw = source.read_bytes()
    config = yaml.load(raw.decode("utf-8-sig"), Loader=_UniqueConfigLoader)
    strategy = StandaloneStrategy(config)
    out = Path(output_dir).resolve()
    validate_output_paths([out], [source, Path(__file__).resolve().parents[1]])
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("Standalone output directory must be new or empty")
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "run_manifest.json"
    record = {"schema_version": INVENTORY_SCHEMA_VERSION, "kind": "bmp_inventory_ensemble",
              "status": "incomplete", "strategy_sha256": hashlib.sha256(raw).hexdigest(),
              "base_seed": strategy.base_seed, "seed_policy": SEED_POLICY,
              "requested_realizations": strategy.n_realizations}
    software = scientific_software_manifest()
    record["software"] = software
    record["rng_streams"] = "seedsequence-spawn-physical-cost-v1"
    write_json(manifest, record)
    # Preserve the exact self-contained strategy bytes for reproducibility.
    with (out / "strategy.yaml").open("xb") as stream:
        stream.write(raw)
    hashes = {}
    for i, seed in enumerate(strategy.worker_seeds(), 1):
        path = out / f"inventory_{i}.json"
        inventory = strategy.generate(i, seed)
        write_json(path, inventory)
        hashes[path.name] = _file_content_sha256(path)
    if scientific_software_manifest() != software:
        raise ValueError("Framework or software environment changed during inventory generation")
    if (_file_content_sha256(out / "strategy.yaml") != record["strategy_sha256"]
            or {p.name for p in out.glob("inventory_*.json")} != set(hashes)
            or any(_file_content_sha256(out / name) != digest for name, digest in hashes.items())):
        raise ValueError("Exported inventory files changed during generation")
    record.update(status="complete", completed_realizations=strategy.n_realizations,
                  inventory_pattern="inventory_{realization_id}.json", inventory_sha256=hashes)
    tmp = out / "run_manifest.json.tmp"
    write_json(tmp, record)
    tmp.replace(manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy", help="Standalone strategy YAML file")
    parser.add_argument("output_dir", help="New or empty output directory")
    args = parser.parse_args(argv)
    try:
        manifest = generate_inventories(args.strategy, args.output_dir)
    except (OSError, ValueError, UnicodeError, yaml.YAMLError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
