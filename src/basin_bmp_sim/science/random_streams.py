"""Named scientific streams for independent evaluation; native annual calls are unchanged."""
from contextlib import contextmanager

from basin_bmp_sim.common.random_streams import scoped_rng

POLICY = "annual-named-science-v1"


@contextmanager
def scientific_stream(ctx, process, *keys):
    """Temporarily select a named stream; preserve original native annual draw order.

    Parameters
    ----------
    ctx : AnnualScientificContext or object
        Annual scientific context providing the full parcel/pollutant order,
        prepared model inputs, named random streams, and scientific
        configuration; realization loads are owned separately by the response
        state.
    process : str
        Named scientific process used to resolve a method or derive its random
        stream.
    keys : tuple
        Additional stable keys used to address the named scientific random
        stream.

    Yields
    ------
    None
        The context body runs with the selected generator installed on ``ctx``.

    Notes
    -----
    When a named scientific seed exists, ``ctx.rng`` is temporarily replaced and restored even if the body raises. Without that seed, the current generator and native draw order are retained.
    """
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
