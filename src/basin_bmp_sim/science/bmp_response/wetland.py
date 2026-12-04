"""Apply pathway-specific pollutant reductions from wetlands."""
from __future__ import annotations

from typing import Any, Dict, Sequence

import numpy as np

from basin_bmp_sim.science.bmp_response.pathway_efficiency import (
    _active_pathways, _apply_pathway_reduction, _get_current_total_load_rate, _get_pathway_load_rates,
)
from basin_bmp_sim.common.logging import log_scope
from basin_bmp_sim.domain.placement import BMPDesign
from basin_bmp_sim.science.bmp_response.records import OUTPUT_REMOVED, OUTPUT_TREATED
from basin_bmp_sim.science.annual.state import AnnualResponseState


def _simulate_wetland(
    self: Any,
    parcel_idx: int,
    eff_maps: Sequence[Dict[str, float]],
    load_rates: np.ndarray,
    bmp_rec: Dict[str, Any],
    bmp_mass_rate_outputs: Dict[str, np.ndarray],
    *,
    design: BMPDesign,
    response_state: AnnualResponseState,
    targets_feedlot: bool = False,
) -> None:
    """Apply a wetland BMP and update parcel loads.

    The supplied wetland design identifies the contributing parcels and the
    fraction of each parcel treated. Apply pathway-specific reductions to
    those fractions and accumulate the treated and removed pollutant loads.

    Parameters
    ----------
    self : Model
        Active simulation model instance.
    parcel_idx : int
        Index of the parcel receiving the wetland BMP.
    eff_maps : sequence of dict[str, float]
        Effectiveness maps, one per pollutant, keyed by pathway name.
    load_rates : numpy.ndarray
        Parcel-by-pollutant areal load-rate array updated in place.
    bmp_rec : dict[str, Any]
        Record for the current BMP placement, updated with wetland metadata.
    bmp_mass_rate_outputs : dict[str, numpy.ndarray]
        Accumulators for treated and removed pollutant loads.
    design : BMPDesign
        Wetland geometry and treated parcel fractions for this placement.

    Returns
    -------
    None
    """
    with log_scope(label="simulate_wetland", logger=self.logger):
        self.logger.verbose("calling simulate_wetland")

        if design is None:
            raise ValueError("Wetland response requires a physical design")
        if design.family != "wetland":
            raise ValueError(f"Expected wetland design, got {design.family!r}")
        bmp_rec.update(design.record_fields())
        for p_idx, treated_area_fraction in design.treated:
            parcel_area_ha = float(self.parcel_area_ha[p_idx])
            self.logger.verbose(
                f"processing wetland-impacted parcel pid={self.parcel_ids[p_idx]}, "
                f"area={parcel_area_ha:.2f} ha, fraction draining={treated_area_fraction:.2f}"
            )

            for pol_idx, pollutant in enumerate(self.pollutants):
                load_rate = float(load_rates[p_idx, pol_idx])
                pathway_load_rates_by_name = _get_pathway_load_rates(
                    self, p_idx, pol_idx, load_rate,
                    response_state=response_state, targets_feedlot=targets_feedlot,
                )
                efficiency_by_pathway = eff_maps[pol_idx]

                treated_baseline_mass_rate_kg_per_yr = sum(pathway_load_rates_by_name.values()) * (parcel_area_ha * treated_area_fraction)
                removed_mass_rate_kg_per_yr = (parcel_area_ha * treated_area_fraction) * sum(
                    pathway_load_rates_by_name[path] * efficiency_by_pathway[path]
                    for path in _active_pathways(self)
                )
                _apply_pathway_reduction(
                    self, p_idx, pol_idx, treated_area_fraction, efficiency_by_pathway,
                    response_state=response_state, targets_feedlot=targets_feedlot,
                )

                bmp_mass_rate_outputs[OUTPUT_TREATED][pol_idx] += treated_baseline_mass_rate_kg_per_yr
                bmp_mass_rate_outputs[OUTPUT_REMOVED][pol_idx] += removed_mass_rate_kg_per_yr
                if response_state.pathway_load_rates is None:
                    updated_load_rate = load_rate - removed_mass_rate_kg_per_yr / parcel_area_ha
                else:
                    updated_load_rate = _get_current_total_load_rate(
                        self, p_idx, pol_idx, load_rate, response_state=response_state,
                    )
                load_rates[p_idx, pol_idx] = updated_load_rate
