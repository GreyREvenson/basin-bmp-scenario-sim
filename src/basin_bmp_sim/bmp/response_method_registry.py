"""Scientific BMP-response dispatch for approved formulation methods.

Practice/CPS resolution lives in practice_registry. This registry selects
how a practice changes scientific model state, without embedding CPS branches
in the watershed model or allowing arbitrary method mixing.
"""
from __future__ import annotations
from basin_bmp_sim.bmp.wetland.response.plet_pathway_efficiency import _simulate_wetland
from basin_bmp_sim.bmp.grassed_waterway.response.plet_pathway_efficiency import _simulate_grassed
from basin_bmp_sim.bmp.infield.response.plet_pathway_efficiency import _simulate_infield

from dataclasses import dataclass
from typing import Callable, Mapping

def _plet_wetland(ctx, parcel_idx, efficiencies, loads, record, mass_rates, design):
    _simulate_wetland(ctx, parcel_idx, efficiencies, loads, record, mass_rates, design=design)


def _plet_grassed(ctx, parcel_idx, efficiencies, loads, record, mass_rates, design):
    _simulate_grassed(ctx, parcel_idx, efficiencies, loads, record, mass_rates, design=design)


def _plet_infield(ctx, parcel_idx, efficiencies, loads, record, mass_rates, design):
    # The legacy in-field scientific method has no separate design argument.
    _simulate_infield(ctx, parcel_idx, efficiencies, loads, record, mass_rates)


@dataclass(frozen=True)
class BMPResponseMethod:
    family: str
    identifier: str
    apply: Callable


RESPONSE_IMPLEMENTATIONS: Mapping[str, Mapping[str, BMPResponseMethod]] = {
    "wetland": {
        "plet_pathway_efficiency": BMPResponseMethod(
            "wetland", "plet_pathway_efficiency", _plet_wetland),
    },
    "grassed": {
        "plet_pathway_efficiency": BMPResponseMethod(
            "grassed", "plet_pathway_efficiency", _plet_grassed),
    },
    "infield": {
        "plet_pathway_efficiency": BMPResponseMethod(
            "infield", "plet_pathway_efficiency", _plet_infield),
    },
}


def resolve_response_method(family: str, identifier: str) -> BMPResponseMethod:
    """Resolve an actual registered response implementation, or fail fast."""
    method = RESPONSE_IMPLEMENTATIONS.get(family, {}).get(identifier)
    if method is None:
        raise ValueError(
            f"Unregistered BMP response method {family}={identifier!r}; "
            f"available: {sorted(RESPONSE_IMPLEMENTATIONS.get(family, {}))}"
        )
    return method
