"""Read and verify completed physical inventory artifacts."""
import re

from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.json_io import decode_json
from basin_bmp_sim.common.provenance import read_bytes_with_sha256, read_verified_bytes, source_file_sha256
from basin_bmp_sim.common.validation import integer
from basin_bmp_sim.domain.inventory import INVENTORY_SCHEMA_VERSION, validate_inventory


def _inventory_manifest(root):
    raw, manifest_digest = read_bytes_with_sha256(root / "run_manifest.json")
    manifest = decode_json(raw)
    if (not isinstance(manifest, dict) or manifest.get("kind") != "bmp_inventory_ensemble"
            or type(manifest.get("schema_version")) is not int or manifest["schema_version"] != INVENTORY_SCHEMA_VERSION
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
    if source_file_sha256(root / "strategy.yaml") != manifest.get("strategy_sha256"):
        raise ValueError("Inventory strategy hash mismatch")
    if "parcel_source" in manifest or "resolved_strategy_sha256" in manifest:
        digest = manifest.get("resolved_strategy_sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or source_file_sha256(root / "resolved_strategy.yaml") != digest:
            raise ValueError("Resolved inventory strategy hash mismatch")
    return manifest, manifest_digest


def inventory_source(root):
    """Verify the inventory file set and contents without loading all records."""
    manifest, digest = _inventory_manifest(root)
    hashes = manifest["inventory_sha256"]
    for name, expected in hashes.items():
        if source_file_sha256(root / name) != expected:
            raise ValueError(f"Inventory hash mismatch: {name}")
    return manifest["requested_realizations"], hashes, digest


def load_inventories(root):
    """Load verified records and the strategy snapshot used to generate them."""
    manifest, digest = _inventory_manifest(root)
    hashes = manifest["inventory_sha256"]
    if "resolved_strategy_sha256" in manifest:
        strategy = read_verified_bytes(root / "resolved_strategy.yaml", manifest["resolved_strategy_sha256"])
    else:
        strategy = read_verified_bytes(root / "strategy.yaml", manifest["strategy_sha256"])
    inventories = {}
    for i in range(1, manifest["requested_realizations"] + 1):
        name = f"inventory_{i}.json"
        inv = decode_json(read_verified_bytes(root / name, hashes[name]))
        validate_inventory(inv)
        if inv["realization_id"] != i:
            raise ValueError("Inventory ID does not match filename")
        inventories[i] = inv
    return inventories, decode_yaml(strategy), hashes, digest
