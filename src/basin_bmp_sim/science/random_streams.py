"""Named scientific streams for independent evaluation; native annual calls are unchanged."""
from contextlib import contextmanager

from basin_bmp_sim.common.random_streams import scoped_rng

POLICY = "annual-named-science-v1"


@contextmanager
def scientific_stream(ctx, process, *keys):
    """Temporarily select a named stream; preserve original native annual draw order."""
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
