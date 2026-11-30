"""Independent physical-inventory evaluation, with no annual BMI dependency.

A model is a callable (inventory, rng) -> metric/location/value mappings.
It may be deterministic, parameter-perturbed, or stochastic. It owns the
scientific interpretation of the physical designs and all response calculations.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import math
from numbers import Real
from typing import Callable

import numpy as np

EVALUATION_SCHEMA_VERSION = 1
EVALUATION_SEED_POLICY = "seedsequence-evaluation-domain-id-v1"


def fields(value, required, optional, label):
    if not isinstance(value, dict) or set(required) - value.keys() or value.keys() - set(required) - set(optional):
        raise ValueError(f"{label}: missing or unknown fields; required={sorted(required)}, optional={sorted(optional)}")
    return value


def integer(value, label, low=0, high=None):
    if type(value) is not int or value < low or (high is not None and value > high):
        raise ValueError(f"{label}: invalid integer")
    return value


def text(value, label):
    if not isinstance(value, str) or not value or value != value.strip() or not value.strip():
        raise ValueError(f"{label}: expected nonempty string without surrounding whitespace")
    return value


def finite(value, label, *, nonnegative=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{label}: expected finite numeric value")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label}: expected finite numeric value") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        raise ValueError(f"{label}: expected finite {'nonnegative ' if nonnegative else ''}numeric value")
    return result


def _list(value, label, *, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(f"{label}: expected {'nonempty ' if nonempty else ''}list")
    return value


def validate_inventory(inventory: dict) -> None:
    """Validate the physical inventory v1 exchange (not scientific suitability).

    Metadata is descriptive; treatment fractions are authoritative. No geometry,
    parcel-domain completeness, or model-specific physical constraints are inferred.
    """
    fields(inventory, {"schema_version", "kind", "realization_id", "seed", "stop_reason",
                       "bmp_count", "total_cost_usd", "placements"}, set(), "inventory")
    if integer(inventory["schema_version"], "inventory schema") != 1 or inventory["kind"] != "bmp_inventory":
        raise ValueError("Expected physical BMP inventory schema v1")
    integer(inventory["realization_id"], "realization_id", 1)
    integer(inventory["seed"], "inventory seed", high=2**64-1)
    if inventory["stop_reason"] not in ("placement_limit", "eligibility_exhausted", "budget_limit"):
        raise ValueError("Unknown inventory stop_reason")
    placements = _list(inventory["placements"], "placements")
    if integer(inventory["bmp_count"], "bmp_count") != len(placements):
        raise ValueError("bmp_count does not match placements")
    pairs, costs = set(), []
    for index, placement in enumerate(placements, 1):
        fields(placement, {"placement_id", "pid", "cps", "cost_usd", "design"}, set(), "placement")
        if integer(placement["placement_id"], "placement_id", 1) != index:
            raise ValueError("placement_id must follow inventory order")
        pair = (text(placement["pid"], "pid"), integer(placement["cps"], "cps", 1))
        if pair in pairs:
            raise ValueError("Duplicate parcel/CPS placement")
        pairs.add(pair)
        cost = placement["cost_usd"]
        costs.append(None if cost is None else finite(cost, "cost_usd", nonnegative=True))
        design = fields(placement["design"], {"family", "metadata", "cost_quantity_ha", "treated"}, set(), "design")
        text(design["family"], "design family")
        if not isinstance(design["metadata"], dict):
            raise ValueError("design metadata must be a mapping")
        finite(design["cost_quantity_ha"], "cost_quantity_ha", nonnegative=True)
        seen = set()
        for treatment in _list(design["treated"], "treated"):
            fields(treatment, {"pid", "fraction"}, set(), "treatment")
            pid = text(treatment["pid"], "treated pid")
            fraction = finite(treatment["fraction"], "treated fraction", nonnegative=True)
            if pid in seen or fraction > 1:
                raise ValueError("Duplicate treated parcel or fraction outside [0, 1]")
            seen.add(pid)
    total = inventory["total_cost_usd"]
    if any(cost is None for cost in costs):
        if total is not None:
            raise ValueError("Inventory with unknown placement costs must have unknown total cost")
    elif total is None or not math.isclose(finite(total, "total_cost_usd", nonnegative=True),
                                          sum(costs), rel_tol=1e-12, abs_tol=1e-9):
        raise ValueError("Inventory total cost does not match placements")
    # Reject non-JSON metadata and nonfinite quantities before invoking a model.
    try:
        json.dumps(inventory, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Inventory must contain finite JSON data") from exc


@dataclass(frozen=True)
class MetricSpec:
    """One numeric response, with a fixed support across all realizations."""

    name: str
    unit: str
    spatial_support: str
    location_ids: tuple[str, ...]
    temporal_support: str
    paired_baseline: bool = False


def parse_metrics(rows: list) -> tuple[MetricSpec, ...]:
    """Validate explicit metric declarations, with no predefined metric names."""
    specs, seen = [], set()
    for row in _list(rows, "metrics", nonempty=True):
        fields(row, {"name", "unit", "spatial_support", "location_ids", "temporal_support"},
               {"paired_baseline"}, "metric")
        name = text(row["name"], "metric name")
        locations = tuple(text(v, "location_id") for v in _list(row["location_ids"], "location_ids", nonempty=True))
        paired = row.get("paired_baseline", False)
        if name in seen or len(set(locations)) != len(locations):
            raise ValueError("Duplicate metric name or location ID")
        if type(paired) is not bool:
            raise ValueError("paired_baseline must be boolean")
        seen.add(name)
        specs.append(MetricSpec(name, text(row["unit"], "unit"), text(row["spatial_support"], "spatial_support"),
                                locations, text(row["temporal_support"], "temporal_support"), paired))
    return tuple(specs)


def evaluation_seed(base_seed: int, realization_id: int) -> int:
    """Domain-separated seed, independent of inventory generation and run order."""
    integer(base_seed, "evaluation_base_seed", high=2**64-1)
    integer(realization_id, "realization_id", 1)
    return int(np.random.SeedSequence([0x4556414C, base_seed, realization_id]).generate_state(1, dtype=np.uint64)[0])


def evaluate_inventory(inventory: dict, evaluator: Callable, metrics: tuple[MetricSpec, ...],
                       evaluation_base_seed: int, *, seed_override: int | None = None) -> dict:
    """Evaluate a fresh copy of an inventory and enforce the declared response schema.

    The evaluator is responsible for using matched environmental conditions for
    paired baselines and scenarios, and for resetting any mutable scientific state.
    The framework owns the evaluation RNG; deterministic models may ignore it.
    Experiment runners may supply an explicit seed_override to distinguish repeats.
    """
    validate_inventory(inventory)
    # Public callers can construct MetricSpec directly, so validate those too.
    from dataclasses import asdict
    metrics = parse_metrics([dict(asdict(m), location_ids=list(m.location_ids)) for m in metrics])
    integer(evaluation_base_seed, "evaluation_base_seed", high=2**64-1)
    seed = (evaluation_seed(evaluation_base_seed, inventory["realization_id"])
            if seed_override is None else integer(seed_override, "evaluation seed", high=2**64-1))
    raw = evaluator(deepcopy(inventory), np.random.default_rng(seed))
    fields(raw, {m.name for m in metrics}, set(), "metric results")
    values = {}
    for spec in metrics:
        locations = fields(raw[spec.name], set(spec.location_ids), set(), f"metric {spec.name} locations")
        required = {"scenario", "baseline"} if spec.paired_baseline else {"scenario"}
        result = values[spec.name] = {}
        for location in spec.location_ids:
            row = fields(locations[location], required, set(), f"{spec.name}/{location}")
            entry = {key: finite(row[key], f"{spec.name}/{location}/{key}") for key in sorted(required)}
            if spec.paired_baseline:
                entry["change"] = finite(entry["scenario"] - entry["baseline"], "scenario minus baseline")
            result[location] = entry
    return {"schema_version": EVALUATION_SCHEMA_VERSION, "kind": "bmp_inventory_evaluation",
            "realization_id": inventory["realization_id"], "inventory_seed": inventory["seed"],
            "evaluation_seed": seed, "bmp_count": inventory["bmp_count"],
            "total_cost_usd": inventory["total_cost_usd"], "values": values}
