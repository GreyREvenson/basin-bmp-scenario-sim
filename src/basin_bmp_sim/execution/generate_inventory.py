"""File-based CLI for standalone BMP inventory generation."""
from __future__ import annotations

import argparse
import csv
from contextlib import ExitStack
import hashlib
from pathlib import Path
import sys

import yaml

from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import write_json
from basin_bmp_sim.common.paths import replace_with_windows_retry, validate_output_paths
from basin_bmp_sim.common.provenance import _file_content_sha256
from basin_bmp_sim.common.provenance import _require_stable_database
from basin_bmp_sim.common.provenance import scientific_software_manifest
from basin_bmp_sim.common.provenance import sqlite_companions
from basin_bmp_sim.config.parcel_source import parcel_source_path
from basin_bmp_sim.config.parcel_source import domain_source_path
from basin_bmp_sim.config.strategy import absolute_strategy_paths
from basin_bmp_sim.config.strategy import cost_source_path
from basin_bmp_sim.config.strategy import resolve_strategy
from basin_bmp_sim.config.strategy import strategy_sources
from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from basin_bmp_sim.bmp_generation.strategy import SEED_POLICY
from basin_bmp_sim.domain.inventory import INVENTORY_SCHEMA_VERSION


def _source_hash(path):
    _require_stable_database(path)
    digest = _file_content_sha256(path)
    _require_stable_database(path)
    return digest


def generate_inventories(strategy_path: str | Path, output_dir: str | Path, *, gis_tables: bool = False) -> Path:
    """Validate a strategy and stream inventories to a fresh output directory."""
    source = Path(strategy_path).resolve(strict=True)
    raw = source.read_bytes()
    config = yaml.load(raw.decode("utf-8-sig"), Loader=_UniqueConfigLoader)
    package = parcel_source_path(config, source.parent)
    domain = domain_source_path(config, source.parent)
    cost = cost_source_path(config, source.parent)
    out = Path(output_dir).resolve()
    protected = [source, Path(__file__).resolve().parents[1]]
    if package is not None:
        protected.extend((package, *sqlite_companions(package)))
    if domain is not None:
        protected.extend((domain, *sqlite_companions(domain)))
    if cost is not None:
        protected.append(cost)
    validate_output_paths([out], protected)
    package_hash = _source_hash(package) if package is not None else None
    domain_hash = _source_hash(domain) if domain is not None else None
    cost_hash = _source_hash(cost) if cost is not None else None
    software = scientific_software_manifest()
    sources = [p for p in (package, domain, cost) if p is not None]
    absolute = absolute_strategy_paths(config, source.parent)
    if strategy_sources(absolute, source.parent) != sources:
        raise ValueError("Strategy input paths changed during preparation")
    resolved = resolve_strategy(absolute, source.parent)
    if package is not None and _source_hash(package) != package_hash:
        raise ValueError("Parcel source changed during strategy preparation")
    if domain is not None and _source_hash(domain) != domain_hash:
        raise ValueError("Domain source changed during strategy preparation")
    if cost is not None and _source_hash(cost) != cost_hash:
        raise ValueError("Cost table changed during strategy preparation")
    strategy = BMPStrategy(resolved)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("Standalone output directory must be new or empty")
    out.mkdir(parents=True, exist_ok=True)
    manifest = out / "run_manifest.json"
    record = {"schema_version": INVENTORY_SCHEMA_VERSION, "kind": "bmp_inventory_ensemble",
              "status": "incomplete", "strategy_sha256": hashlib.sha256(raw).hexdigest(),
              "base_seed": strategy.base_seed, "seed_policy": SEED_POLICY,
              "requested_realizations": strategy.n_realizations}
    record["software"] = software
    record["landscape_sha256"] = strategy.landscape_sha256
    if domain is not None:
        record["domain_source"] = {"path": str(domain), "sha256": domain_hash}
    record["rng_streams"] = "seedsequence-spawn-physical-cost-v1"
    snapshot = out / "resolved_strategy.yaml"
    if package is not None:
        record["parcel_source"] = {"path": str(package), "sha256": package_hash}
    if cost is not None:
        record["cost_source"] = {"path": str(cost), "sha256": cost_hash}
    if package is not None or cost is not None:
        snapshot_bytes = yaml.safe_dump(resolved, sort_keys=False, allow_unicode=True).encode("utf-8")
        record["resolved_strategy_sha256"] = hashlib.sha256(snapshot_bytes).hexdigest()
    write_json(manifest, record)
    if package is not None or cost is not None:
        with snapshot.open("xb") as stream:
            stream.write(snapshot_bytes)
    # Preserve the exact original strategy bytes for provenance.
    with (out / "strategy.yaml").open("xb") as stream:
        stream.write(raw)
    hashes = {}
    gis_hashes = {}
    with ExitStack() as stack:
        if gis_tables:
            placements = csv.writer(stack.enter_context((out / "placements.csv").open("x", newline="", encoding="utf-8")))
            treatments = csv.writer(stack.enter_context((out / "treatments.csv").open("x", newline="", encoding="utf-8")))
            placements.writerow(["realization_id", "placement_id", "pid", "cps", "design_family", "cost_quantity_ha", "cost_usd", "feature_id"])
            treatments.writerow(["realization_id", "placement_id", "host_pid", "cps", "pid", "fraction"])
        for i, seed in enumerate(strategy.worker_seeds(), 1):
            path = out / f"inventory_{i}.json"
            inventory = strategy.generate(i, seed)
            write_json(path, inventory)
            hashes[path.name] = _file_content_sha256(path)
            if gis_tables:
                for p in inventory["placements"]:
                    design = p["design"]
                    placements.writerow([i, p["placement_id"], p["pid"], p["cps"], design["family"],
                                         design["cost_quantity_ha"], p["cost_usd"], p.get("feature_id")])
                    for t in design["treated"]:
                        treatments.writerow([i, p["placement_id"], p["pid"], p["cps"], t["pid"], t["fraction"]])
    if gis_tables:
        gis_hashes = {name: _file_content_sha256(out / name) for name in ("placements.csv", "treatments.csv")}
    if package is not None and _source_hash(package) != package_hash:
        raise ValueError("Parcel source changed during inventory generation")
    if domain is not None and _source_hash(domain) != domain_hash:
        raise ValueError("Domain source changed during inventory generation")
    if (strategy_sources(config, source.parent) != sources
            or _file_content_sha256(source) != record["strategy_sha256"]):
        raise ValueError("Strategy source changed during inventory generation")
    if cost is not None and _source_hash(cost) != cost_hash:
        raise ValueError("Cost table changed during inventory generation")
    if (package is not None or cost is not None) and _file_content_sha256(snapshot) != record["resolved_strategy_sha256"]:
        raise ValueError("Resolved strategy changed during inventory generation")
    if scientific_software_manifest() != software:
        raise ValueError("Framework or software environment changed during inventory generation")
    if (_file_content_sha256(out / "strategy.yaml") != record["strategy_sha256"]
            or {p.name for p in out.glob("inventory_*.json")} != set(hashes)
            or any(_file_content_sha256(out / name) != digest for name, digest in (hashes | gis_hashes).items())):
        raise ValueError("Exported inventory files changed during generation")
    record.update(status="complete", completed_realizations=strategy.n_realizations,
                  inventory_pattern="inventory_{realization_id}.json", inventory_sha256=hashes)
    if gis_tables:
        record["gis_table_sha256"] = gis_hashes
    tmp = out / "run_manifest.json.tmp"
    write_json(tmp, record)
    replace_with_windows_retry(tmp, manifest)
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("strategy", help="Standalone strategy YAML file")
    parser.add_argument("output_dir", help="New or empty output directory")
    parser.add_argument("--gis-tables", action="store_true", help="Export normalized placement and treatment CSV tables")
    args = parser.parse_args(argv)
    try:
        manifest = generate_inventories(args.strategy, args.output_dir, gis_tables=args.gis_tables)
    except (OSError, ValueError, UnicodeError, yaml.YAMLError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
