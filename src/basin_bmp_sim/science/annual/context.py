"""Worker scientific state and shared stochastic sampling operations."""
from __future__ import annotations
from typing import Any, Dict, Mapping
from numpy.random import default_rng
from basin_bmp_sim.common.sampling import (
    _piecewise_quantile_sample, _sample_from_stats, _trunc_normal,
)
from basin_bmp_sim.science.bmp_response.sampling import _sample_efficiency_map


class AnnualScientificContext:
    """Isolated per-worker context, built from the validated shared payload.

    The input mapping is read explicitly. Input tables and lookup structures
    are treated as read-only; mutable scientific arrays are initialized by
    the annual model. Each context owns its RNG and realization state.
    """
    _sample_from_stats = _sample_from_stats
    _piecewise_quantile_sample = _piecewise_quantile_sample
    _trunc_normal = _trunc_normal
    _sample_efficiency_map = _sample_efficiency_map

    REQUIRED = (
        "data", "parcel_ids", "pid_to_index", "pollutants", "parcel_area_ha", "parcel_perim_m",
        "parcel_out_oids", "parcel_up_idxs", "parcel_selection_ids",
        "parcel_selection_probs", "selection_source_idxs", "outlet_oids",
        "outlet_target_map", "outlet_mean_map", "delivery_coeffs",
        "bmp_efficiency_stats", "pollutant_load_rate_stats", "load_generation_mode",
        "bmp_cps", "bmp_selection_probs", "pathway_names",
        "pollutant_load_rate_pathway_fractions", "pollutant_load_rate_is_aggregate",
    )

    def __init__(self, cfg: Dict[str, Any], shared: Mapping[str, Any], logger, seed: int) -> None:
        forbidden = {"cfg", "rng", "logger"}.intersection(shared)
        if forbidden:
            raise ValueError(f"Shared payload cannot override local fields: {sorted(forbidden)}")
        self.cfg = cfg
        self.logger = logger
        self.rng = default_rng(seed)
        absent = [name for name in self.REQUIRED if name not in shared]
        if absent:
            raise ValueError(f"Missing shared model inputs: {', '.join(absent)}")
        # The payload is input data, not an arbitrary object namespace.  In
        # particular it cannot replace the local configuration, RNG, methods,
        # or realization state. Keep the fields consumed by scientific code
        # explicit; worker-local mutable arrays are initialized by the model.
        self.data = shared["data"]
        self.parcel_ids = shared["parcel_ids"]
        self.pid_to_index = {str(pid): int(idx) for pid, idx in shared["pid_to_index"].items()}
        self.pollutants = shared["pollutants"]
        self.parcel_area_ha = shared["parcel_area_ha"]
        self.parcel_perim_m = shared["parcel_perim_m"]
        self.parcel_out_oids = shared["parcel_out_oids"]
        self.parcel_up_idxs = shared["parcel_up_idxs"]
        self.parcel_selection_ids = shared["parcel_selection_ids"]
        self.parcel_selection_probs = shared["parcel_selection_probs"]
        self.selection_source_idxs = shared["selection_source_idxs"]
        self.outlet_oids = shared["outlet_oids"]
        self.outlet_target_map = shared["outlet_target_map"]
        self.outlet_mean_map = shared["outlet_mean_map"]
        self.delivery_coeffs = shared["delivery_coeffs"]
        self.bmp_efficiency_stats = shared["bmp_efficiency_stats"]
        self.pollutant_load_rate_stats = shared["pollutant_load_rate_stats"]
        self.load_generation_mode = shared["load_generation_mode"]
        self.bmp_cps = shared["bmp_cps"]
        self.bmp_selection_probs = shared["bmp_selection_probs"]
        self.load_generation = shared.get("load_generation")
        self.plet_inputs = shared.get("plet_inputs")
        self.rusle_inputs = shared.get("rusle_inputs")
        self.pollutant_concentrations = shared.get("pollutant_concentrations")
        self.groundwater_concentrations = shared.get("groundwater_concentrations")
        self.pathway_names = shared["pathway_names"]
        self.pollutant_load_rate_pathway_fractions = shared["pollutant_load_rate_pathway_fractions"]
        self.pollutant_load_rate_is_aggregate = shared["pollutant_load_rate_is_aggregate"]
        self.groundwater_loads = shared.get("groundwater_loads", False)
        self.afo_inputs = shared.get("afo_inputs")
        self.feedlot_bmp_cps = set(shared.get("feedlot_bmp_cps") or ())
