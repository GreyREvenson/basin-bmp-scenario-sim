"""Draw a BMP practice from prepared selection probabilities."""
from __future__ import annotations

from typing import Any

from basin_bmp_sim.domain.practices import practice_report_name


def _select_bmp_type(self: Any) -> int:
    """Randomly choose the next BMP CPS code.

    The selection is made from the probability table produced by
    :func:`basin_bmp_sim.bmp_generation.selection._get_bmp_selection_probs` and stored on the model as
    ``self.bmp_selection_probs``.

    Returns
    -------
    int
        Selected BMP CPS code.
    """
    idx = self.rng.choice(len(self.bmp_cps), p=self.bmp_selection_probs)
    cps = int(self.bmp_cps[idx])
    self.logger.verbose(f"selected bmp {cps} ({practice_report_name(cps)})")
    return cps
