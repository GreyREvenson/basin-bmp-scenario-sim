"""Shared physical host/practice selection for native annual and independent generation."""
from typing import Any

import numpy as np
import pandas as pd

from basin_bmp_sim.bmp_generation.costs import _estimate_costs_for_probabilities
from basin_bmp_sim.bmp_generation.eligibility import BMPEligibilityPool
from basin_bmp_sim.common.columns import COL_CPS, COL_PROBABILITY
from basin_bmp_sim.config.keys import (
    CFG_BMP_SEL,
    CFG_BMP_SEL_PROB_VIA_COSTS,
    CFG_DETERMINISTIC_BMP_TYPE_ORDER,
    CFG_DETERMINISTIC_PARCEL_ORDER,
)
from basin_bmp_sim.domain.annual_input_keys import DATA_BMP_COST, DATA_CPS
from basin_bmp_sim.domain.placement import PlacementChoice


def _get_bmp_selection_probs(self: Any) -> pd.DataFrame:
    """Use validated explicit weights, deterministic cost estimates, or equal weights.

    Explicit CSVs are read by configuration loading, before selection is prepared.
    Preserve the supplied row order because it defines the RNG choice index.
    """
    explicit = self.data.get("bmp_selection_table")
    if explicit is not None:
        return explicit
    if self.cfg.get(CFG_BMP_SEL):
        raise ValueError("Configured bmp_sel requires a validated bmp_selection_table in prepared inputs")
    if self.cfg[CFG_BMP_SEL_PROB_VIA_COSTS] and self.data[DATA_BMP_COST] is not None:
        self.logger.info("estimating BMP selection probabilities via cost heuristics")
        return _estimate_costs_for_probabilities(self)[[COL_CPS, COL_PROBABILITY]]
    cps = self.data[DATA_CPS]
    return pd.DataFrame({COL_CPS: cps, COL_PROBABILITY: np.full(len(cps), 1.0 / len(cps))})


class PhysicalPlacementSelector:
    """Own the eligibility pool and selection cursor, not scientific state."""

    def __init__(self, ctx, cfg, *, feedlot_bmp_cps=(), afo_host_pids=(),
                 eligible_cps_by_pid=None):
        self._pool = BMPEligibilityPool(
            selection_pids=ctx.parcel_selection_ids,
            bmp_cps=ctx.bmp_cps,
            bmp_probabilities=ctx.bmp_selection_probs,
            feedlot_bmp_cps=feedlot_bmp_cps,
            afo_host_pids=afo_host_pids,
            parcel_probabilities=ctx.parcel_selection_probs,
            deterministic_parcels=bool(cfg.get(CFG_DETERMINISTIC_PARCEL_ORDER, False)),
            deterministic_bmps=bool(cfg.get(CFG_DETERMINISTIC_BMP_TYPE_ORDER, False)),
            eligible_cps_by_pid=eligible_cps_by_pid,
        )
        self._cursor = 0

    def next_placement(self, ctx) -> PlacementChoice | None:
        indices = self._pool.active_selection_indices()
        if len(indices) == 0:
            return None
        selection_index = ctx._sample_parcel_index(eligible_indices=indices)
        parcel_index = int(ctx.selection_source_idxs[selection_index])
        pid = str(ctx.parcel_ids[parcel_index])
        cps, self._cursor = self._pool.select_bmp(pid, ctx.rng, self._cursor)
        return PlacementChoice(parcel_index, pid, int(cps))

    def mark_applied(self, placement: PlacementChoice) -> None:
        self._pool.record_placement(placement.pid, placement.cps)
