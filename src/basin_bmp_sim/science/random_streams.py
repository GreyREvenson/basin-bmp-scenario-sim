"""Named scientific streams for independent evaluation; coupled calls are unchanged."""
from contextlib import contextmanager

from basin_bmp_sim.interfaces.uncertainty import scoped_rng

POLICY = "annual-named-science-v1"


@contextmanager
def scientific_stream(ctx, process, *keys):
    """Temporarily select a named stream; preserve original coupled draw order."""
    root = getattr(ctx, "scientific_seed", None)
    if root is None:
        yield
        return
    previous = ctx.rng
    ctx.rng = scoped_rng(root, "realization", POLICY, process, *keys)
    try:
        yield
    finally:
        ctx.rng = previous


def animal_rows(rows):
    """Enumerate cohorts within each operation/species without merging their draws."""
    counts = {}
    for row in rows:
        identity = (str(row["afo_id"]), str(row["species"]))
        ordinal = counts.get(identity, 0)
        counts[identity] = ordinal + 1
        yield (*identity, ordinal), row
