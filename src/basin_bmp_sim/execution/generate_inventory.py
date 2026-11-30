"""File-based CLI for standalone BMP inventory generation."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

import yaml

from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.execution.input_provenance import scientific_software_manifest
from basin_bmp_sim.scenarios.standalone import StandaloneStrategy, INVENTORY_SCHEMA_VERSION, SEED_POLICY


def _write_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
        stream.write("\n")


def generate_inventories(strategy_path: str | Path, output_dir: str | Path) -> Path:
    """Validate a strategy and stream inventories to a fresh output directory."""
    source = Path(strategy_path).resolve(strict=True)
    raw = source.read_bytes()
    config = yaml.load(raw.decode("utf-8-sig"), Loader=_UniqueConfigLoader)
    strategy = StandaloneStrategy(config)
    out = Path(output_dir).resolve()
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
    _write_json(manifest, record)
    # Preserve the exact self-contained strategy bytes for reproducibility.
    with (out / "strategy.yaml").open("xb") as stream:
        stream.write(raw)
    for i, seed in enumerate(strategy.worker_seeds(), 1):
        _write_json(out / f"inventory_{i}.json", strategy.generate(i, seed))
    if scientific_software_manifest() != software:
        raise ValueError("Framework or software environment changed during inventory generation")
    record.update(status="complete", completed_realizations=strategy.n_realizations,
                  inventory_pattern="inventory_{realization_id}.json")
    tmp = out / "run_manifest.json.tmp"
    _write_json(tmp, record)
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
