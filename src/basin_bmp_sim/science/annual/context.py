"""Prepared scientific inputs and random sampling for one annual worker."""
from __future__ import annotations
from typing import Any, Dict
from numpy.random import default_rng
from basin_bmp_sim.common.sampling import (
    _piecewise_quantile_sample, _sample_from_stats, _trunc_normal,
)
from basin_bmp_sim.science.bmp_response.sampling import _sample_efficiency_map
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs


class AnnualScientificContext:
    """Scientific inputs and sampling operations used to initialize a realization.

    The context owns the random stream. Each model realization owns its
    baseline, evolving loads and AFO response state.
    """
    _sample_from_stats = _sample_from_stats
    _piecewise_quantile_sample = _piecewise_quantile_sample
    _trunc_normal = _trunc_normal
    _sample_efficiency_map = _sample_efficiency_map

    def __init__(self, cfg: Dict[str, Any], prepared: PreparedAnnualInputs, logger, seed: int) -> None:
        """Initialize an isolated annual scientific context from prepared inputs.

        Parameters
        ----------
        cfg : mapping
            Annual scientific configuration with resolved input paths and the
            scientific settings required by this loader or evaluator.
        prepared : PreparedAnnualInputs
            Read-only prepared scientific inputs shared across independently
            initialized realizations.
        logger : logging.Logger
            Logger receiving validation, preparation, or realization diagnostics;
            framework loggers also support the verbose level.
        seed : int
            Unsigned 64-bit seed for reproducible initialization of the
            realization.
        """
        if not isinstance(prepared, PreparedAnnualInputs):
            raise TypeError("AnnualScientificContext requires PreparedAnnualInputs")
        self.cfg = cfg
        self.logger = logger
        self.rng = default_rng(seed)
        self.scientific_seed = seed
        self.parcel_ids = prepared.parcel_ids
        self.pid_to_index = prepared.pid_to_index
        self.pollutants = prepared.pollutants
        self.parcel_area_ha = prepared.parcel_area_ha
        self.parcel_perim_m = prepared.parcel_perim_m
        self.parcel_out_oids = prepared.parcel_out_oids
        self.parcel_up_idxs = prepared.parcel_up_idxs
        self.outlet_oids = prepared.outlet_oids
        self.outlet_target_map = prepared.outlet_target_map
        self.outlet_mean_map = prepared.outlet_mean_map
        self.delivery_coeffs = prepared.delivery_coeffs
        self.bmp_efficiency_stats = prepared.bmp_efficiency_stats
        self.pollutant_load_rate_stats = prepared.pollutant_load_rate_stats
        self.load_generation_mode = prepared.load_generation_mode
        self.bmp_cps = prepared.bmp_cps
        self.load_generation = prepared.load_generation
        self.plet_inputs = prepared.plet_inputs
        self.rusle_inputs = prepared.rusle_inputs
        self.pollutant_concentrations = prepared.pollutant_concentrations
        self.groundwater_concentrations = prepared.groundwater_concentrations
        self.pathway_names = prepared.pathway_names
        self.pollutant_load_rate_pathway_fractions = prepared.pollutant_load_rate_pathway_fractions
        self.pollutant_load_rate_is_aggregate = prepared.pollutant_load_rate_is_aggregate
        self.groundwater_loads = prepared.groundwater_loads
        self.afo_inputs = prepared.afo_inputs
        self.feedlot_bmp_cps = prepared.feedlot_bmp_cps
