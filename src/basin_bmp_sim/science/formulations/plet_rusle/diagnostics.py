"""Derived PLET/RUSLE hydrology, sediment and per-parcel parameter diagnostics."""

from __future__ import annotations

from typing import Any, Mapping

from basin_bmp_sim.science.formulations.plet_rusle.parameters import RUSLE_REQUIRED_INPUTS
from basin_bmp_sim.science.hydrology.infiltration_plet_balance import plet_annual_infiltration_in
from basin_bmp_sim.science.hydrology.runoff_plet_curve_number import plet_annual_surface_runoff_in
from basin_bmp_sim.science.sediment.soil_loss_rusle import rusle_sediment_load_rate_kg_ha_yr


def calculate_load_diagnostics(parameters: Mapping[str, Any], *, process_methods=None) -> dict[str, float]:
    """Report runoff, infiltration and RUSLE sediment from the selected process methods."""
    runoff = process_methods.runoff if process_methods is not None else plet_annual_surface_runoff_in
    infiltration = process_methods.infiltration if process_methods is not None else plet_annual_infiltration_in
    sediment = process_methods.sediment if process_methods is not None else rusle_sediment_load_rate_kg_ha_yr
    event_rainfall, event_runoff, annual_storm_runoff, annual_runoff = runoff(parameters)
    has_rusle = all(name in parameters for name in RUSLE_REQUIRED_INPUTS)
    sediment_load_rate_kg_ha_yr = sediment(parameters) if has_rusle else 0.0
    return {
        "event_rainfall_in": float(event_rainfall),
        "event_runoff_in": float(event_runoff),
        "annual_storm_runoff_in": float(annual_storm_runoff),
        "annual_runoff_in": float(annual_runoff),
        "annual_infiltration_in": float(infiltration(parameters)),
        "sediment_load_rate_kg_ha_yr": float(sediment_load_rate_kg_ha_yr),
    }


def build_parameter_diagnostics(ctx, sid: int, load_state, *, process_methods=None) -> list[dict]:
    """Return realized process parameters and derived PLET/RUSLE diagnostics."""
    if load_state is None:
        return []
    result: list[dict] = []
    for parcel_idx, pid_i in enumerate(ctx.parcel_ids):
        initial_params = load_state.baseline_parameters[parcel_idx]
        final_params = load_state.parameters[parcel_idx]
        initial_conc = load_state.baseline_concentrations[parcel_idx]
        final_conc = load_state.concentrations[parcel_idx]
        initial_gw_conc = load_state.baseline_groundwater_concentrations[parcel_idx]
        final_gw_conc = load_state.groundwater_concentrations[parcel_idx]
        row: dict[str, Any] = {"scenario": sid, "pid": str(pid_i)}
        for key in sorted(set(initial_params) | set(final_params)):
            row[f"initial_{key}"] = initial_params.get(key)
            row[f"final_{key}"] = final_params.get(key)
        for pol in sorted(set(initial_conc) | set(final_conc)):
            label = str(pol).lower()
            row[f"initial_concentration_{label}_mg_l"] = initial_conc.get(pol)
            row[f"final_concentration_{label}_mg_l"] = final_conc.get(pol)
        for pol in sorted(set(initial_gw_conc) | set(final_gw_conc)):
            label = str(pol).lower()
            row[f"initial_groundwater_concentration_{label}_mg_l"] = initial_gw_conc.get(pol)
            row[f"final_groundwater_concentration_{label}_mg_l"] = final_gw_conc.get(pol)
        for pol_idx, pol in enumerate(ctx.pollutants):
            label = str(pol).lower()
            for path_idx, path in enumerate(ctx.pathway_names):
                path_label = str(path).lower().replace(" ", "_")
                initial_pathway_load_rate = float(
                    load_state.baseline_pathway_load_rates[parcel_idx, pol_idx, path_idx]
                )
                final_pathway_load_rate = float(
                    load_state.pathway_load_rates[parcel_idx, pol_idx, path_idx]
                )
                # Explicit annual areal-load-rate columns.
                row[f"initial_{path_label}_{label}_load_rate_kg_ha_yr"] = initial_pathway_load_rate
                row[f"final_{path_label}_{label}_load_rate_kg_ha_yr"] = final_pathway_load_rate
        for key, value in calculate_load_diagnostics(initial_params, process_methods=process_methods).items():
            row[f"initial_{key}"] = value
        for key, value in calculate_load_diagnostics(final_params, process_methods=process_methods).items():
            row[f"final_{key}"] = value
        result.append(row)
    return result
