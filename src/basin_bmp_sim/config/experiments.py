"""Validate explicit crossed uncertainty experiments without sampling."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from basin_bmp_sim.common.validation import fields, finite, integer, text
from basin_bmp_sim.common.random_streams import SCOPES

CLASSIFICATIONS = frozenset({"aleatory", "epistemic", "structural", "mixed"})


@dataclass(frozen=True)
class ExperimentSpec:
    """Balanced inventory/parameter/replicate design and uncertainty metadata."""

    parameter_sets: int
    replicates: int
    parameter_draws: dict
    inventory_ids: tuple[int, ...] | None
    sources: tuple[dict, ...]


def parse_experiment(value, fixed_parameters: dict) -> ExperimentSpec:
    """Validate a balanced crossed experiment and its uncertainty declarations.

    Parameters
    ----------
    value : dict
        Experiment configuration with parameter-set and replicate counts and
        optional outer draws, IDs, and source metadata.
    fixed_parameters : dict
        Evaluator parameters already fixed outside the outer sampling
        specification.

    Returns
    -------
    ExperimentSpec
        Validated outer parameter-set and replicate counts, supported epistemic
        draw specifications, optional inventory subset, and uncertainty-source
        metadata.

    Raises
    ------
    ValueError
        If counts, epistemic distributions, inventory IDs, source metadata, or
        fixed/sampled parameter declarations violate the experiment contract.
    """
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
