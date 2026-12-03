"""Physical BMP placement and design values shared by generation and science.

These records contain geometry and identifiers, never scientific response draws.
The physical inventory JSON has its own validated public schema in inventory.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class PlacementChoice:
    parcel_index: int
    pid: str
    cps: int



@dataclass(frozen=True)
class BMPDesign:
    """Physical implementation, independent of pollutant model state.

    ``treated`` uses indices into the full hydrologic parcel universe, not
    the BMP-eligible selection sub-universe. ``metadata`` contains existing
    BMP output fields, so model responses do not have to sample or infer them.
    """
    family: str
    metadata: tuple[tuple[str, float | str | None], ...]
    treated: tuple[tuple[int, float], ...]
    cost_quantity_ha: float

    def record_fields(self) -> dict[str, float | str | None]:
        return dict(self.metadata)

    def to_dict(self) -> dict[str, Any]:
        return {"family": self.family, "metadata": [list(p) for p in self.metadata],
                "treated": [list(p) for p in self.treated],
                "cost_quantity_ha": self.cost_quantity_ha}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "BMPDesign":
        return cls(
            family=str(value["family"]),
            metadata=tuple((str(k), v) for k, v in value["metadata"]),
            treated=tuple((int(i), float(f)) for i, f in value["treated"]),
            cost_quantity_ha=float(value["cost_quantity_ha"]),
        )
