"""Version-1 completed records for exact replay of annual realizations.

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
from basin_bmp_sim.domain.placement import BMPDesign, PlacementChoice
from basin_bmp_sim.science.bmp_response.records import BMPResponseInputs

ANNUAL_REPLAY_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class PlacementReplayRecord:
    """One completed implementation and its recorded scientific draws.

    Both the cost and realized recovery gains are required. Pending scientific
    operations use BMPResponseInputs and cannot be serialized as this record.
    """
    choice: PlacementChoice
    design: BMPDesign
    efficiency_by_pollutant: tuple[tuple[tuple[str, float], ...], ...]
    failed: bool
    recovery_effect_scale: float
    cost_usd: float
    recovery_gains: tuple[float, ...]

    def response_inputs(self) -> BMPResponseInputs:
        """Reuse the recorded scientific inputs without a new response draw.

        Returns
        -------
        BMPResponseInputs
            Physical design and fixed scientific response draws for replay without
            resampling.
        """
        return BMPResponseInputs(
            self.choice, self.design, self.efficiency_by_pollutant,
            self.failed, self.recovery_effect_scale, self.recovery_gains,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize a completed placement and its recorded scientific draws.

        Returns
        -------
        dict
            Version-1 placement fields with cost in USD and dimensionless response
            and recovery factors.
        """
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
    def from_dict(cls, value: dict[str, Any]) -> "PlacementReplayRecord":
        """Reconstruct one completed annual placement from its JSON fields.

        Parameters
        ----------
        value : dict
            Serialized version-1 placement record, including physical design and
            scientific response draws.

        Returns
        -------
        PlacementReplayRecord
            Reconstructed placement; domain-specific replay compatibility is checked
            before execution.
        """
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
class AnnualReplayRecord:
    """Versioned record of a completed annual realization.

    Efficiencies, failure and AFO recovery draws belong here because replay
    reproduces a scientific realization. Model-independent experiments use
    the separate physical inventory contract in ``domain.inventory``.
    ``scenario_id`` and the other version-1 JSON fields retain their names.
    """
    scenario_id: int
    seed: int
    parcel_ids_digest: str
    load_generation_mode: str
    placements: tuple[PlacementReplayRecord, ...]
    schema_version: int = ANNUAL_REPLAY_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        """Serialize the annual identity and all completed placement records.

        Returns
        -------
        dict
            Versioned replay object containing scenario, seed, parcel order and
            scientific draws.
        """
        return {
            "schema_version": self.schema_version,
            "scenario_id": self.scenario_id,
            "seed": self.seed,
            "parcel_ids_digest": self.parcel_ids_digest,
            "load_generation_mode": self.load_generation_mode,
            "placements": [placement.to_dict() for placement in self.placements],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "AnnualReplayRecord":
        """Reconstruct a supported annual replay record from JSON-compatible values.

        Parameters
        ----------
        value : dict
            Version-1 annual replay record with ordered completed placements.

        Returns
        -------
        AnnualReplayRecord
            Reconstructed replay whose compatibility is checked against the
            executing domain.
        """
        if int(value["schema_version"]) != ANNUAL_REPLAY_SCHEMA_VERSION:
            raise ValueError(f"Unsupported scenario schema version: {value['schema_version']}")
        return cls(
            scenario_id=int(value["scenario_id"]), seed=int(value["seed"]),
            parcel_ids_digest=str(value["parcel_ids_digest"]),
            load_generation_mode=str(value["load_generation_mode"]),
            placements=tuple(PlacementReplayRecord.from_dict(v) for v in value["placements"]),
        )

    def save(self, path: str | Path) -> None:
        """Atomically replace a replay file with finite UTF-8 JSON.

        Parameters
        ----------
        path : pathlib.Path
            Filesystem path of the artifact being read or written.
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Save atomically and without numpy or private model-state objects.
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.to_dict(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
        replace_with_windows_retry(tmp, path)

    @classmethod
    def load(cls, path: str | Path) -> "AnnualReplayRecord":
        """Read a versioned annual replay from a UTF-8 JSON file.

        Parameters
        ----------
        path : pathlib.Path
            Filesystem path of the artifact being read or written.

        Returns
        -------
        AnnualReplayRecord
            Reconstructed completed realization and its scientific response draws.
        """
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
