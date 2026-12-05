"""Approved process implementations used by annual watershed formulations.

Each identifier resolves to a scientific callable. The formulation registry
declares which combinations an annual model can use.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Callable, Mapping

from basin_bmp_sim.science.hydrology.plet_runoff import plet_annual_surface_runoff_in
from basin_bmp_sim.science.hydrology.plet_infiltration import plet_annual_infiltration_in
from basin_bmp_sim.science.sediment.rusle_delivery import rusle_sediment_load_rate_kg_ha_yr
from basin_bmp_sim.science.formulations.plet_rusle.pathway_loads import calculate_plet_pathway_load_rates


@dataclass(frozen=True)
class ProcessImplementation:
    """Scientific function plus its persistent configuration identifier."""
    process: str
    identifier: str
    compute: Callable


def _initialize_statistical_pathway_loads(ctx, logger, *, response_state):
    from basin_bmp_sim.science.formulations.statistical import initialize_statistical_baseline
    return initialize_statistical_baseline(ctx, len(ctx.pollutants), logger, response_state=response_state)


# Distinct process categories prevent accidentally using a runoff function as
# an infiltration or nutrient implementation merely because it is callable.
PROCESS_IMPLEMENTATIONS: Mapping[str, Mapping[str, ProcessImplementation]] = {
    "runoff": {
        "plet_curve_number": ProcessImplementation(
            "runoff", "plet_curve_number", plet_annual_surface_runoff_in),
    },
    "infiltration": {
        "plet_balance": ProcessImplementation(
            "infiltration", "plet_balance", plet_annual_infiltration_in),
    },
    "sediment": {
        "rusle": ProcessImplementation(
            "sediment", "rusle", rusle_sediment_load_rate_kg_ha_yr),
    },
    "nutrients": {
        "plet_emc": ProcessImplementation(
            "nutrients", "plet_emc", calculate_plet_pathway_load_rates),
    },
    "baseline_loads": {
        # Statistical sampling is an independently callable model method.
        "statistical_pathway_loads": ProcessImplementation(
            "baseline_loads", "statistical_pathway_loads", _initialize_statistical_pathway_loads),
    },
}


def resolve_process_method(process: str, identifier: str) -> ProcessImplementation:
    """Resolve a registered algorithm, rejecting unknown processes and IDs."""
    impl = PROCESS_IMPLEMENTATIONS.get(process, {}).get(identifier)
    if impl is None:
        raise ValueError(
            f"Unregistered scientific process method {process}={identifier!r}; "
            f"available: {sorted(PROCESS_IMPLEMENTATIONS.get(process, {}))}"
        )
    return impl


@dataclass(frozen=True)
class PletProcessMethods:
    """Callable scientific kernels comprising an approved PLET formulation."""
    runoff: Callable
    infiltration: Callable
    sediment: Callable
    nutrients: Callable


_PLET_PROCESSES = ("runoff", "infiltration", "sediment", "nutrients")


def validate_plet_process_set(methods: Mapping[str, object]) -> None:
    """Require one entry for each process used by the PLET/RUSLE equations."""
    if set(methods) != set(_PLET_PROCESSES):
        raise ValueError(
            "PLET/RUSLE formulation process set must contain exactly "
            f"{sorted(_PLET_PROCESSES)}; got {sorted(methods)}"
        )


def resolve_process_kernels(methods: Mapping[str, str]) -> dict[str, Callable]:
    """Bind each configured process to its registered scientific function."""
    return {
        process: resolve_process_method(process, identifier).compute
        for process, identifier in methods.items()
    }


def resolve_plet_process_methods(methods: Mapping[str, str]) -> PletProcessMethods:
    """Resolve a complete PLET/RUSLE process selection."""
    validate_plet_process_set(methods)
    ordered = {name: methods[name] for name in _PLET_PROCESSES}
    return PletProcessMethods(**resolve_process_kernels(ordered))
