"""Sample prepared AFO parameters and identify animal cohorts for named draws."""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from basin_bmp_sim.common.distributions import sample_stats_bounded
from basin_bmp_sim.science.random_streams import scientific_stream

from .parameters import _finite


def animal_rows(rows):
    """Enumerate cohorts within each operation/species without merging their draws."""
    counts = {}
    for row in rows:
        identity = (str(row["afo_id"]), str(row["species"]))
        ordinal = counts.get(identity, 0)
        counts[identity] = ordinal + 1
        yield (*identity, ordinal), row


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


def sample_animal_counts(ctx: Any, animals: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Copy each cohort with its realized head count for this annual baseline."""
    realized = []
    for identity, animal in animal_rows(animals):
        cohort = dict(animal)
        with scientific_stream(ctx, "animal_population", *identity):
            cohort["count"] = _draw(ctx, animal, "count")
        realized.append(cohort)
    return realized
