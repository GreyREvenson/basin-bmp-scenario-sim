"""Version-1 records for exact replay of coupled annual realizations.

These records retain scientific response draws as well as physical designs.
Independent evaluation exchanges physical inventories from ``domain.inventory``
so that the same implementation can be evaluated under different scientific
assumptions. The existing replay JSON keys, including ``scenario_id``, are
unchanged by the Python type and module names.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from basin_bmp_sim.common.paths import replace_with_windows_retry
from basin_bmp_sim.implementation.bmp_designs import BMPDesign
from basin_bmp_sim.implementation.placement_selection import PlacementChoice

COUPLED_REPLAY_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class CoupledPlacementRecord:
    """One coupled implementation and its scientific response draws.

    ``cost_usd`` and ``recovery_gains`` are filled after the model response to
    preserve the established order of AFO-recovery and cost random draws.
    This record also serves the annual adapter's placement transaction; it is
    not the model-independent physical inventory exchange record.
    """
    choice: PlacementChoice
    design: BMPDesign
    efficiency_by_pollutant: tuple[tuple[tuple[str, float], ...], ...]
    failed: bool
    recovery_effect_scale: float
    cost_usd: float | None = None
    recovery_gains: tuple[float, ...] | None = None

    def efficiency_maps(self) -> list[dict[str, float]]:
        return [dict(row) for row in self.efficiency_by_pollutant]

    def to_dict(self) -> dict[str, Any]:
        if self.cost_usd is None or self.recovery_gains is None:
            raise ValueError("Cannot serialize an incomplete BMP placement")
        return {
            "parcel_index": self.choice.parcel_index,
            "pid": self.choice.pid,
            "cps": self.choice.cps,
            "design": self.design.to_dict(),
            "efficiency_by_pollutant": [dict(row) for row in self.efficiency_by_pollutant],
            "failed": self.failed,
            "recovery_effect_scale": self.recovery_effect_scale,
            "cost_usd": self.cost_usd,
            "recovery_gains": list(self.recovery_gains),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CoupledPlacementRecord":
        cost = float(value["cost_usd"])
        if not math.isfinite(cost) or cost < 0:
            raise ValueError("Scenario placement cost must be finite and nonnegative")
        rows = tuple(tuple((str(k), float(v)) for k, v in row.items())
                     for row in value["efficiency_by_pollutant"])
        return cls(
            choice=PlacementChoice(int(value["parcel_index"]), str(value["pid"]), int(value["cps"])),
            design=BMPDesign.from_dict(value["design"]),
            efficiency_by_pollutant=rows,
            failed=bool(value["failed"]),
            recovery_effect_scale=float(value["recovery_effect_scale"]),
            cost_usd=cost,
            recovery_gains=tuple(float(v) for v in value["recovery_gains"]),
        )


@dataclass(frozen=True)
class CoupledReplayRecord:
    """Versioned record of a completed coupled annual realization.

    Efficiencies, failure and AFO recovery draws belong here because replay
    reproduces a scientific realization. Model-independent experiments use
    the separate physical inventory contract in ``domain.inventory``.
    ``scenario_id`` and the other version-1 JSON fields retain their names.
    """
    scenario_id: int
    seed: int
    parcel_ids_digest: str
    load_generation_mode: str
    placements: tuple[CoupledPlacementRecord, ...]
    schema_version: int = COUPLED_REPLAY_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "scenario_id": self.scenario_id,
            "seed": self.seed,
            "parcel_ids_digest": self.parcel_ids_digest,
            "load_generation_mode": self.load_generation_mode,
            "placements": [placement.to_dict() for placement in self.placements],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "CoupledReplayRecord":
        if int(value["schema_version"]) != COUPLED_REPLAY_SCHEMA_VERSION:
            raise ValueError(f"Unsupported scenario schema version: {value['schema_version']}")
        return cls(
            scenario_id=int(value["scenario_id"]), seed=int(value["seed"]),
            parcel_ids_digest=str(value["parcel_ids_digest"]),
            load_generation_mode=str(value["load_generation_mode"]),
            placements=tuple(CoupledPlacementRecord.from_dict(v) for v in value["placements"]),
        )

    def save(self, path: str | Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Save atomically and without numpy or private model-state objects.
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
        replace_with_windows_retry(tmp, path)

    @classmethod
    def load(cls, path: str | Path) -> "CoupledReplayRecord":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
