"""Prepare reproducible outer parameter sets for inventory experiments."""
from __future__ import annotations
from basin_bmp_sim.common.validation import finite, integer
from basin_bmp_sim.common.random_streams import scoped_rng
from basin_bmp_sim.config.experiments import ExperimentSpec

def draw_parameter_set(spec: ExperimentSpec, base_seed: int, parameter_set_id: int) -> dict:
    """Sample independent named epistemic parameters, shared by every inner run.

    Parameters
    ----------
    spec : ExperimentSpec
        Validated outer parameter distributions and requested experiment
        dimensions.
    base_seed : int
        Unsigned 64-bit base seed used to derive reproducible scientific
        streams.
    parameter_set_id : int
        Positive one-based outer scientific parameter-set identifier.

    Returns
    -------
    dict of str to float
        Finite sampled parameter values shared across all inventories and
        replicates of this outer set.
    """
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
