"""Explicit sampling design for independent inventory evaluation experiments."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np

from basin_bmp_sim.interfaces.inventory_evaluation import fields, finite, integer, text

SCOPES = frozenset({"ensemble", "parameter_set", "realization", "region", "parcel", "bmp"})
CLASSIFICATIONS = frozenset({"aleatory", "epistemic", "structural", "mixed"})
EXPERIMENT_SEED_POLICY = "sha256-keyed-experiment-v1"


def scoped_seed(root_seed: int, scope: str, *keys: str | int) -> int:
    """Derive an order-independent stream from a root, scope and stable IDs.

    Reusing an identical key deliberately reproduces a stream. Use different
    named process/parameter keys for distinct draws; include parent IDs where
    appropriate. A stream's scope does not assert scientific independence.
    """
    integer(root_seed, "root_seed", high=2**64-1)
    if not isinstance(scope, str) or scope not in SCOPES or not keys:
        raise ValueError("Unknown sampling scope or missing scope keys")
    for key in keys:
        if type(key) is int:
            integer(key, "scope key")
        else:
            text(key, "scope key")
    encoded = json.dumps([EXPERIMENT_SEED_POLICY, root_seed, scope, *keys],
                         ensure_ascii=True, separators=(",", ":")).encode("ascii")
    return int.from_bytes(sha256(encoded).digest()[:8], "little")


def scoped_rng(root_seed: int, scope: str, *keys: str | int) -> np.random.Generator:
    """Construct a reproducible RNG for a named scope (not a mutable RNG cache)."""
    return np.random.default_rng(scoped_seed(root_seed, scope, *keys))


@dataclass(frozen=True)
class ExperimentSpec:
    parameter_sets: int
    replicates: int
    parameter_draws: dict
    inventory_ids: tuple[int, ...] | None
    sources: tuple[dict, ...]


def parse_experiment(value, fixed_parameters: dict) -> ExperimentSpec:
    """Validate a balanced crossed experiment and its uncertainty declarations."""
    fields(value, {"parameter_sets", "replicates"},
           {"parameter_draws", "inventory_ids", "sources"}, "experiment")
    outer = integer(value["parameter_sets"], "parameter_sets", 1)
    repeats = integer(value["replicates"], "replicates", 1)
    raw = value.get("parameter_draws", {})
    if not isinstance(raw, dict):
        raise ValueError("parameter_draws must be a mapping")
    draws = {}
    for name, row in raw.items():
        text(name, "parameter name")
        if name in fixed_parameters:
            raise ValueError(f"Parameter {name} cannot be both fixed and sampled")
        if not isinstance(row, dict) or row.get("classification") != "epistemic":
            raise ValueError(f"Outer parameter {name} must be explicitly classified as epistemic")
        kind = row.get("distribution")
        required = {"classification", "distribution"}
        if kind == "uniform":
            fields(row, required | {"low", "high"}, set(), name)
            low, high = finite(row["low"], name), finite(row["high"], name)
            if low >= high or not np.isfinite(high - low):
                raise ValueError(f"{name}: uniform requires finite increasing bounds")
            draws[name] = dict(row, low=low, high=high)
        elif kind == "normal":
            fields(row, required | {"mean", "sd"}, set(), name)
            mean, sd = finite(row["mean"], name), finite(row["sd"], name)
            if sd <= 0:
                raise ValueError(f"{name}: normal sd must be positive")
            draws[name] = dict(row, mean=mean, sd=sd)
        elif kind == "discrete":
            fields(row, required | {"values"}, set(), name)
            if not isinstance(row["values"], list) or len(row["values"]) < 2:
                raise ValueError(f"{name}: discrete requires at least two numeric values")
            vals = [finite(v, name) for v in row["values"]]
            if len(set(vals)) != len(vals):
                raise ValueError(f"{name}: discrete values must be distinct")
            draws[name] = dict(row, values=vals)
        else:
            raise ValueError(f"{name}: distribution must be uniform, normal or discrete")
    if outer > 1 and not draws:
        raise ValueError("Multiple parameter_sets require epistemic parameter_draws")
    ids = value.get("inventory_ids")
    if "inventory_ids" in value:
        if not isinstance(ids, list) or not ids:
            raise ValueError("inventory_ids must be a nonempty list")
        ids = tuple(integer(i, "inventory_id", 1) for i in ids)
        if len(set(ids)) != len(ids):
            raise ValueError("Duplicate inventory_ids")
        ids = tuple(sorted(ids))
    sources = value.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("sources must be a list")
    seen = set()
    for row in sources:
        fields(row, {"name", "classification", "scope", "description"}, set(), "uncertainty source")
        name = text(row["name"], "source name")
        if name in seen:
            raise ValueError("Duplicate uncertainty source name")
        seen.add(name)
        if text(row["classification"], "classification") not in CLASSIFICATIONS:
            raise ValueError("Unknown uncertainty classification")
        if text(row["scope"], "scope") not in SCOPES:
            raise ValueError("Unknown sampling scope")
        text(row["description"], "source description")
    return ExperimentSpec(outer, repeats, draws, ids, tuple(dict(r) for r in sources))


def draw_parameter_set(spec: ExperimentSpec, base_seed: int, parameter_set_id: int) -> dict:
    """Sample independent named epistemic parameters, shared by every inner run."""
    integer(parameter_set_id, "parameter_set_id", 1, spec.parameter_sets)
    values = {}
    for name, row in sorted(spec.parameter_draws.items()):
        rng = scoped_rng(base_seed, "parameter_set", parameter_set_id, name)
        kind = row["distribution"]
        if kind == "uniform":
            value = rng.uniform(row["low"], row["high"])
        elif kind == "normal":
            value = rng.normal(row["mean"], row["sd"])
        else:
            value = rng.choice(row["values"])
        values[name] = finite(value, name)
    return values


def experiment_evaluation_seed(base_seed: int, parameter_set_id: int,
                               inventory_id: int, replicate_id: int) -> int:
    for value in (parameter_set_id, inventory_id, replicate_id):
        integer(value, "experiment ID", 1)
    return scoped_seed(base_seed, "realization", "scientific_evaluation",
                       parameter_set_id, inventory_id, replicate_id)
