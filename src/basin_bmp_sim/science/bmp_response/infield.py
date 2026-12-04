"""Apply pathway-specific pollutant reductions from in-field BMPs."""
from __future__ import annotations

from typing import Any, Dict, Sequence

import numpy as np

from basin_bmp_sim.science.bmp_response.pathway_efficiency import (
    _active_pathways, _apply_pathway_reduction, _get_current_total_load_rate, _get_pathway_load_rates,
)
from basin_bmp_sim.common.logging import log_scope
from basin_bmp_sim.science.bmp_response.records import OUTPUT_REMOVED, OUTPUT_TREATED
from basin_bmp_sim.science.annual.state import AnnualResponseState


def _simulate_infield(
    self: Any,
    parcel_idx: int,
    eff_maps: Sequence[Dict[str, float]],
    load_rates: np.ndarray,
    bmp_rec: Dict[str, Any],
    bmp_mass_rate_outputs: Dict[str, np.ndarray],
    *,
    response_state: AnnualResponseState,
    targets_feedlot: bool = False,
) -> None:
    """Apply an in-field BMP to the selected parcel.

    In-field BMPs are treated as covering the whole parcel. The function
    therefore applies each pollutant's pathway-specific effectiveness across
    the full parcel area and updates both the output accumulators and the
    areal load-rate array in place.

    Parameters
    ----------
    self : Model
        Active simulation model instance.
    parcel_idx : int
        Index of the parcel receiving the BMP.
    eff_maps : sequence of dict[str, float]
        Effectiveness maps, one per pollutant, keyed by pathway name.
    load_rates : numpy.ndarray
        Parcel-by-pollutant areal load-rate array updated in place.
    bmp_rec : dict[str, Any]
        Record for the current BMP placement.
    bmp_mass_rate_outputs : dict[str, numpy.ndarray]
        Accumulators for treated and removed pollutant loads.

    Returns
    -------
    None
    """
    with log_scope(label="simulate_infield", logger=self.logger):
        self.logger.verbose("calling _simulate_infield")

        parcel_area_ha = float(self.parcel_area_ha[parcel_idx])
        for pol_idx, pollutant in enumerate(self.pollutants):
            load_rate = float(load_rates[parcel_idx, pol_idx])
            pathway_load_rates_by_name = _get_pathway_load_rates(
                self, parcel_idx, pol_idx, load_rate,
                response_state=response_state, targets_feedlot=targets_feedlot,
            )
            efficiency_by_pathway = eff_maps[pol_idx]

            treated_baseline_mass_rate_kg_per_yr = sum(pathway_load_rates_by_name.values()) * parcel_area_ha
            removed_mass_rate_kg_per_yr = parcel_area_ha * sum(
                pathway_load_rates_by_name[path] * efficiency_by_pathway[path]
                for path in _active_pathways(self)
            )
            _apply_pathway_reduction(
                self, parcel_idx, pol_idx, 1.0, efficiency_by_pathway,
                response_state=response_state, targets_feedlot=targets_feedlot,
            )

            bmp_mass_rate_outputs[OUTPUT_TREATED][pol_idx] += treated_baseline_mass_rate_kg_per_yr
            bmp_mass_rate_outputs[OUTPUT_REMOVED][pol_idx] += removed_mass_rate_kg_per_yr
            if response_state.pathway_load_rates is None:
                updated_load_rate = load_rate - removed_mass_rate_kg_per_yr / parcel_area_ha
            else:
                updated_load_rate = _get_current_total_load_rate(
                    self, parcel_idx, pol_idx, load_rate, response_state=response_state,
                )
            load_rates[parcel_idx, pol_idx] = updated_load_rate

