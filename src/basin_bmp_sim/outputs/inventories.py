"""Read and verify completed physical inventory artifacts."""
from hashlib import sha256
import re

from basin_bmp_sim.common.json_io import decode_json
from basin_bmp_sim.common.validation import integer
from basin_bmp_sim.domain.inventory import INVENTORY_SCHEMA_VERSION
from basin_bmp_sim.common.provenance import _file_content_sha256
import yaml
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.domain.inventory import validate_inventory


def inventory_source(root):
    raw = (root / "run_manifest.json").read_bytes()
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
    if _file_content_sha256(root / "strategy.yaml") != manifest.get("strategy_sha256"):
        raise ValueError("Inventory strategy hash mismatch")
    if "parcel_source" in manifest or "resolved_strategy_sha256" in manifest:
        digest = manifest.get("resolved_strategy_sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest) or _file_content_sha256(root / "resolved_strategy.yaml") != digest:
            raise ValueError("Resolved inventory strategy hash mismatch")
    for name, digest in hashes.items():
        if _file_content_sha256(root / name) != digest:
            raise ValueError(f"Inventory hash mismatch: {name}")
    return n, hashes, sha256(raw).hexdigest()


def _read(path, expected=None):
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f'Artifact hash mismatch: {path}')
    return raw, digest


def _yaml(raw):
    return yaml.load(raw.decode('utf-8-sig'), Loader=_UniqueConfigLoader)


def _verified(path, digest):
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError(f'Missing artifact hash: {path}')
    return _read(path, digest)[0]


def load_inventories(root):
    n, hashes, digest = inventory_source(root)
    manifest = decode_json(_verified(root / 'run_manifest.json', digest))
    snapshot = 'resolved_strategy.yaml' if 'resolved_strategy_sha256' in manifest else 'strategy.yaml'
    config = _yaml(_verified(root / snapshot, manifest['resolved_strategy_sha256' if snapshot.startswith('resolved') else 'strategy_sha256']))
    inventories = {}
    for i in range(1, n+1):
        name = f'inventory_{i}.json'
        inv = decode_json(_verified(root / name, hashes[name]))
        validate_inventory(inv)
        if inv['realization_id'] != i:
            raise ValueError('Inventory ID does not match filename')
        inventories[i] = inv
    return inventories, config, hashes, digest
