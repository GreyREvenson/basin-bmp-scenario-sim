"""Internal scientific inputs for applying one already chosen physical BMP.

Response inputs are not completed replay evidence. They have no economic
value and are not serialized as a physical inventory or a completed run.
"""
from __future__ import annotations

from dataclasses import dataclass

from basin_bmp_sim.domain.placement import BMPDesign, PlacementChoice


@dataclass(frozen=True)
class BMPResponseInputs:
    """Physical design and realized scientific response inputs for one BMP.

    ``recovery_gains`` is absent when annual recovery must still be sampled.
    A completed replay supplies its recorded gains, including an empty tuple
    when the BMP has no recovery effect. The distinction prevents resampling.
    """

    choice: PlacementChoice
    design: BMPDesign
    efficiency_by_pollutant: tuple[tuple[tuple[str, float], ...], ...]
    failed: bool
    recovery_effect_scale: float
    recovery_gains: tuple[float, ...] | None = None

    def efficiency_maps(self) -> list[dict[str, float]]:
        return [dict(row) for row in self.efficiency_by_pollutant]
