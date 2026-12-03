"""Detached placement inputs for the native sequential annual workflow.

The scientific realization owns its load state. This placement context copies
physical inputs, selection state and cost/response configuration. The native
coordinator explicitly supplies the same RNG object to the scientific and
placement contexts to preserve their established interleaved draw order.
Scientific load arrays are never copied into the placement context.
"""
from __future__ import annotations

from copy import deepcopy

import numpy as np

from basin_bmp_sim.domain.annual_input_keys import (
    DATA_BMP_COST,
    DATA_AVG_AREA_HA,
    DATA_AVG_PERIM_M,
)
from basin_bmp_sim.common.sampling import (
    _piecewise_quantile_sample, _sample_from_stats, _trunc_normal,
)
from basin_bmp_sim.bmp_generation.costs import _get_bmp_cost
from basin_bmp_sim.domain.parcel import _sample_parcel_index
from basin_bmp_sim.science.bmp_response.sampling import _sample_efficiency_map


class AnnualPlacementContext:
    """Generator-owned physical, response-sampling and cost inputs."""

    _sample_from_stats = _sample_from_stats
    _piecewise_quantile_sample = _piecewise_quantile_sample
    _trunc_normal = _trunc_normal
    _sample_efficiency_map = _sample_efficiency_map
    _get_bmp_cost = _get_bmp_cost
    _sample_parcel_index = _sample_parcel_index

    _FIELDS = (
        "parcel_ids", "pid_to_index", "parcel_area_ha", "parcel_perim_m",
        "parcel_up_idxs", "parcel_selection_ids", "parcel_selection_probs",
        "selection_source_idxs", "bmp_cps", "bmp_selection_probs",
        "pollutants", "pathway_names", "outlet_oids", "bmp_efficiency_stats",
        "feedlot_bmp_cps", "afo_inputs", "load_generation_mode",
    )

    def __init__(self, source, seed: int):
        self.cfg = deepcopy(source.cfg)
        self.logger = source.logger
        self.rng = np.random.default_rng(seed)
        for key in self._FIELDS:
            setattr(self, key, deepcopy(getattr(source, key)))
        # The native coordinator validates identity/topology before using these
        # physical values. Preserve the historical scalar/array representation
        # directly, without serializing a numerical exchange packet.
        self.parcel_area_ha = np.asarray(self.parcel_area_ha, dtype=np.float64).copy()
        self.parcel_perim_m = np.asarray(self.parcel_perim_m, dtype=np.float64).copy()
        self.selection_source_idxs = np.asarray(self.selection_source_idxs, dtype=np.int64).copy()
        self.parcel_selection_probs = np.asarray(self.parcel_selection_probs, dtype=np.float64).copy()
        self.parcel_up_idxs = [[int(i) for i in row] for row in self.parcel_up_idxs]
        self.data = {key: deepcopy(source.data.get(key)) for key in
                     (DATA_BMP_COST, DATA_AVG_AREA_HA, DATA_AVG_PERIM_M)}
        # Keep any custom instance sampler overrides in test/extension contexts.
        for key in ("_sample_from_stats", "_sample_efficiency_map", "_get_bmp_cost"):
            if key in source.__dict__:
                setattr(self, key, source.__dict__[key])
