"""Shared physical host/practice selection for coupled and standalone generation."""
from dataclasses import dataclass

from basin_bmp_sim.domain.constants import (
    CFG_DETERMINISTIC_PARCEL_ORDER, CFG_DETERMINISTIC_BMP_TYPE_ORDER,
)
from basin_bmp_sim.implementation.eligibility import BMPEligibilityPool


@dataclass(frozen=True)
class PlacementChoice:
    parcel_index: int
    pid: str
    cps: int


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
