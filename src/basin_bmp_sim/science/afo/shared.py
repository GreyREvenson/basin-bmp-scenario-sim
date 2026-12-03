"""Sampling and validation primitives shared by AFO processes."""

from __future__ import annotations
from typing import Any, Mapping, Sequence
import numpy as np
import pandas as pd
from basin_bmp_sim.science.afo.parameters import AFO_SPECIES_ALIASES as _SPECIES_ALIAS, AFO_SPECIES
from basin_bmp_sim.common.distributions import sample_stats_bounded

def _animal_species(value: Any) -> str:
    species = str(value).strip().lower()
    species = _SPECIES_ALIAS.get(species, species)
    if species not in AFO_SPECIES:
        raise ValueError(f"Unknown AFO species {value!r}; expected one of {', '.join(AFO_SPECIES)}")
    return species


def _need_columns(df: pd.DataFrame, name: str, required: Sequence[str]) -> None:
    missing = set(required).difference(df.columns)
    if missing:
        raise ValueError(f"{name} is missing required columns: {sorted(missing)}")


def _finite(value: Any, name: str, low: float = 0., high: float = float("inf")) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not np.isfinite(out) or not low <= out <= high:
        raise ValueError(f"{name} must be finite and in [{low}, {high}]")
    return out


def _draw(
    ctx: Any,
    row: Mapping[str, Any],
    key: str,
    *,
    default: float | None = None,
    fraction: bool = False,
    minimum: float = 0.,
    maximum: float | None = None,
) -> float:
    """Draw a prepared scalar or canonical statistics mapping.

    Input validation belongs to preparation; realized physical bounds still
    apply here (including scenario-dependent receiver capacity).
    """
    supplied = row.get(key, default)
    if supplied is None:
        raise ValueError(f"Missing prepared AFO parameter {key}")
    if isinstance(supplied, Mapping):
        if maximum is not None or minimum > 0.:
            value = sample_stats_bounded(ctx, supplied, low=minimum, high=maximum)
        else:
            value = ctx._sample_from_stats(
                supplied, kind="fraction" if fraction else "nonnegative"
            )
    else:
        value = supplied
    return _finite(value, key, minimum, 1 if fraction else
                   (maximum if maximum is not None else float("inf")))
