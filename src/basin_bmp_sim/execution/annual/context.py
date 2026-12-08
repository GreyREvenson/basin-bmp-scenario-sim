"""Worker-local physical, cost and response inputs for native annual placement."""
from __future__ import annotations

from copy import deepcopy
import logging
from typing import Any, Mapping

import numpy as np

from basin_bmp_sim.bmp_generation.annual_inputs import PreparedPlacementInputs
from basin_bmp_sim.bmp_generation.costs import _get_bmp_cost
from basin_bmp_sim.common.sampling import (
    _piecewise_quantile_sample, _sample_from_stats, _trunc_normal,
)
from basin_bmp_sim.domain.annual_input_keys import (
    DATA_AVG_AREA_HA, DATA_AVG_PERIM_M, DATA_BMP_COST,
)
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from basin_bmp_sim.science.bmp_response.sampling import _sample_efficiency_map


class AnnualPlacementContext:
    """Inputs and mutable sampling state for one native placement generator."""

    _sample_from_stats = _sample_from_stats
    _piecewise_quantile_sample = _piecewise_quantile_sample
    _trunc_normal = _trunc_normal
    _sample_efficiency_map = _sample_efficiency_map
    _get_bmp_cost = _get_bmp_cost

    def __init__(
        self, cfg: Mapping[str, Any], scientific_inputs: PreparedAnnualInputs,
        placement_inputs: PreparedPlacementInputs, logger: logging.Logger, seed: int,
    ) -> None:
        """Prepare isolated mutable placement inputs and a worker-local random stream.

        Parameters
        ----------
        cfg : mapping
            Resolved native annual model and placement configuration.
        scientific_inputs : PreparedAnnualInputs
            Validated scientific domain, ordered parcel geometry and BMP response
            distributions.
        placement_inputs : PreparedPlacementInputs
            Physical selection weights, eligible practices, design quantities and
            cost inputs.
        logger : logging.Logger
            Logger receiving diagnostic and progress messages.
        seed : int
            Unsigned worker seed reproducing the native realization random draw
            sequence.
        """
        self.cfg = deepcopy(cfg)
        self.logger = logger
        self.rng = np.random.default_rng(seed)

        self.parcel_ids = scientific_inputs.parcel_ids
        self.pid_to_index = dict(scientific_inputs.pid_to_index)
        self.parcel_area_ha = np.array(scientific_inputs.parcel_area_ha, dtype=float, copy=True)
        self.parcel_perim_m = np.array(scientific_inputs.parcel_perim_m, dtype=float, copy=True)
        self.parcel_up_idxs = scientific_inputs.parcel_up_idxs
        self.outlet_oids = scientific_inputs.outlet_oids
        self.pollutants = scientific_inputs.pollutants
        self.pathway_names = scientific_inputs.pathway_names
        self.bmp_efficiency_stats = deepcopy(scientific_inputs.bmp_efficiency_stats)
        self.feedlot_bmp_cps = scientific_inputs.feedlot_bmp_cps
        self.load_generation_mode = scientific_inputs.load_generation_mode

        self.afo_inputs = deepcopy(placement_inputs.afo_cost_inputs)
        self.parcel_selection_ids = placement_inputs.parcel_selection_ids
        self.parcel_selection_probs = np.array(placement_inputs.parcel_selection_probs, dtype=float)
        self.selection_source_idxs = placement_inputs.selection_source_idxs
        self.bmp_cps = placement_inputs.bmp_cps
        self.bmp_selection_probs = placement_inputs.bmp_selection_probs
        cost = placement_inputs.bmp_cost
        self.data = {
            DATA_BMP_COST: None if cost is None else cost.copy(deep=True),
            DATA_AVG_AREA_HA: placement_inputs.avg_area_ha,
            DATA_AVG_PERIM_M: placement_inputs.avg_perim_m,
        }
