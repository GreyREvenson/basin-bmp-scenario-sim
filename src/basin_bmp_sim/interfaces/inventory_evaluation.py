"""Independent physical-inventory evaluation, with no annual BMI dependency.

A model is a callable (inventory, rng) -> metric/location/value mappings.
It may be deterministic, parameter-perturbed, or stochastic. It owns the
scientific interpretation of the physical designs and all response calculations.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Callable

import numpy as np

from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text
from basin_bmp_sim.domain.inventory import validate_inventory

EVALUATION_SCHEMA_VERSION = 1
EVALUATION_SEED_POLICY = "seedsequence-evaluation-domain-id-v1"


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
    for row in list_value(rows, "metrics", nonempty=True):
        fields(row, {"name", "unit", "spatial_support", "location_ids", "temporal_support"},
               {"paired_baseline"}, "metric")
        name = text(row["name"], "metric name")
        locations = tuple(text(v, "location_id") for v in list_value(row["location_ids"], "location_ids", nonempty=True))
        paired = row.get("paired_baseline", False)
        if name in seen or len(set(locations)) != len(locations):
            raise ValueError("Duplicate metric name or location ID")
        if type(paired) is not bool:
            raise ValueError("paired_baseline must be boolean")
        seen.add(name)
        specs.append(MetricSpec(name, text(row["unit"], "unit"), text(row["spatial_support"], "spatial_support"),
                                locations, text(row["temporal_support"], "temporal_support"), paired))
    return tuple(specs)


def validate_evaluator_metrics(evaluator, requested):
    """Compare the evaluator's own declaration, if provided, to requested metrics.

    Existing user-defined callables without a declaration remain responsible for
    their semantic labels. Bundled evaluators always declare their metrics.
    """
    declared = getattr(evaluator, "metric_specs", None)
    if declared is None:
        return
    supported = {m.name: m for m in parse_metrics(declared)}
    if set(supported) != {m.name for m in requested}:
        raise ValueError("Evaluator metric names do not match requested metrics")
    for spec in requested:
        actual = supported[spec.name]
        for field in ("unit", "spatial_support", "temporal_support", "paired_baseline"):
            if getattr(actual, field) != getattr(spec, field):
                raise ValueError(f"Evaluator metric {spec.name}: incompatible {field}; expected {getattr(actual, field)!r}")
        if set(actual.location_ids) != set(spec.location_ids):
            raise ValueError(f"Evaluator metric {spec.name}: incompatible location_ids")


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
    validate_evaluator_metrics(evaluator, metrics)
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
