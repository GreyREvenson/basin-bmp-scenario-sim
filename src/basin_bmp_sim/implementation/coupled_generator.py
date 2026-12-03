"""Generate or replay implementations in the coupled annual workflow.

The generator combines physical placement and design with scientific response
sampling. It preserves the established RNG order one placement at a time:
baseline loads precede the first placement, and AFO recovery precedes cost.
Completed replay records reuse the selection, design, response and cost draws.
Model-independent generation is implemented separately in ``strategy``.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import replace
from typing import Any, Optional

from basin_bmp_sim.science.afo.feedlot import feedlot_bmp_cost_quantities
from basin_bmp_sim.bmp.practice_registry import design_family
from basin_bmp_sim.implementation.placement_selection import PlacementChoice, PhysicalPlacementSelector
from basin_bmp_sim.domain.constants import (
    CFG_BMP_FAIL_RATE, CFG_BMP_FAIL_REDUCTION,
    DEFAULT_BMP_FAIL_REDUCTION,
    OUTPUT_WETLAND_AREA, OUTPUT_CATCHMENT_RATIO, OUTPUT_IMPACTED_PIDS,
    OUTPUT_BUFFER_AREA, OUTPUT_LINEAR_LENGTH, OUTPUT_PORTION_TREATED,
)
from basin_bmp_sim.implementation.bmp_designs import sample_bmp_design
from basin_bmp_sim.implementation.coupled_replay import CoupledPlacementRecord, CoupledReplayRecord
from basin_bmp_sim.science.random_streams import scientific_stream


def parcel_digest(ctx: Any) -> str:
    return hashlib.sha256(json.dumps(list(map(str, ctx.parcel_ids)), separators=(",", ":")).encode()).hexdigest()


def sample_bmp_response(ctx: Any, cps: int, *, identity=()) -> tuple[tuple[tuple[tuple[str, float], ...], ...], bool, float]:
    """Draw efficiency and failure without selecting or designing a BMP."""
    maps = []
    for pol_idx, pol in enumerate(ctx.pollutants):
        with scientific_stream(ctx, "bmp_efficiency", *identity, str(pol)):
            maps.append(ctx._sample_efficiency_map(cps, pol_idx))
    failed_flag = False
    scale = 1.0
    fr_cfg = ctx.cfg[CFG_BMP_FAIL_RATE]
    fail_rate = float(fr_cfg if fr_cfg is not None else 0.0)
    if fail_rate > 0.0:
        with scientific_stream(ctx, "bmp_failure", *identity):
            failed = int(ctx.rng.choice([0, 1], p=[1.0 - fail_rate, fail_rate]))
        if failed == 1:
            red_cfg = ctx.cfg[CFG_BMP_FAIL_REDUCTION]
            reduction = float(red_cfg if red_cfg is not None else DEFAULT_BMP_FAIL_REDUCTION)
            maps = [{k: float(v) * reduction for k, v in emap.items()} for emap in maps]
            scale = reduction
            failed_flag = True
            ctx.logger.verbose(
                f"BMP failure triggered for cps={cps}; scaling efficiencies by {reduction:.2f}"
            )
    return tuple(tuple((k, float(v)) for k, v in row.items()) for row in maps), failed_flag, scale


class CoupledImplementationGenerator:
    """Own BMP placement, efficiency, failure, design, and cost sampling.

    During generation each placement is completed after the model's AFO
    recovery operation. This preserves the established random draw order;
    AFO recovery is a scientific effect rather than a physical design.
    """

    def __init__(self, ctx: Any, cfg: dict[str, Any], *,
                 replay: CoupledReplayRecord | None = None) -> None:
        self._selector = PhysicalPlacementSelector(
            ctx, cfg, feedlot_bmp_cps=ctx.feedlot_bmp_cps,
            afo_host_pids=(op["pid"] for op in (ctx.afo_inputs or {}).get("operations", [])),
        )
        self._replay = replay
        self._replay_cursor = 0
        self._placements: list[CoupledPlacementRecord] = []
        self.total_bmp = 0
        self.total_cost = 0.0

    def validate_replay(self, ctx: Any, scenario_id: int, seed: int) -> None:
        """Reject mismatched or malformed coupled replay records before execution."""
        scenario = self._replay
        if scenario is None:
            return
        if scenario.scenario_id != scenario_id or scenario.seed != seed:
            raise ValueError("Replay scenario ID/seed must match requested execution")
        if scenario.parcel_ids_digest != parcel_digest(ctx):
            raise ValueError("Replay parcel IDs/order do not match the current watershed")
        if scenario.load_generation_mode != ctx.load_generation_mode:
            raise ValueError("Replay load-generation formulation does not match")
        seen: set[tuple[str, int]] = set()
        for placement in scenario.placements:
            c = placement.choice
            if (c.pid, c.cps) in seen:
                raise ValueError(f"Duplicate replay BMP placement: {c.pid}, CPS {c.cps}")
            seen.add((c.pid, c.cps))
            if c.parcel_index < 0 or c.parcel_index >= len(ctx.parcel_ids) or str(ctx.parcel_ids[c.parcel_index]) != c.pid:
                raise ValueError("Replay BMP host parcel index/PID mismatch")
            if c.cps not in ctx.bmp_cps or placement.design.family != design_family(c.cps):
                raise ValueError("Replay BMP practice/response family is not configured")
            if len(placement.efficiency_by_pollutant) != len(ctx.pollutants):
                raise ValueError("Replay pollutant efficiency array length mismatch")
            for maps in placement.efficiency_by_pollutant:
                if set(dict(maps)) != set(ctx.pathway_names):
                    raise ValueError("Replay efficiency pathways do not match selected formulation")
                if any(not math.isfinite(v) or v > 1 for _, v in maps):
                    raise ValueError("Replay efficiency values are invalid")
            if not placement.design.treated or placement.design.treated[0][0] != c.parcel_index:
                raise ValueError("Replay design must treat its host parcel first")
            affected_idxs = [i for i, _ in placement.design.treated]
            if len(set(affected_idxs)) != len(affected_idxs):
                raise ValueError("Replay design contains duplicate treated parcels")
            if any(i < 0 or i >= len(ctx.parcel_ids) or not math.isfinite(fraction)
                   or not 0 <= fraction <= 1 for i, fraction in placement.design.treated):
                raise ValueError("Replay treatment parcel/fraction is invalid")
            if not math.isfinite(placement.design.cost_quantity_ha) or placement.design.cost_quantity_ha < 0:
                raise ValueError("Replay cost quantity is invalid")
            metadata = placement.design.record_fields()
            if len(metadata) != len(placement.design.metadata):
                raise ValueError("Replay BMP design has duplicate metadata keys")
            if placement.design.family == "wetland":
                if not math.isfinite(float(metadata[OUTPUT_WETLAND_AREA])) or float(metadata[OUTPUT_WETLAND_AREA]) <= 0:
                    raise ValueError("Replay wetland area must be positive and finite")
                if not math.isfinite(float(metadata[OUTPUT_CATCHMENT_RATIO])) or float(metadata[OUTPUT_CATCHMENT_RATIO]) < 0:
                    raise ValueError("Replay wetland catchment ratio must be nonnegative and finite")
                impacted = ",".join(str(ctx.parcel_ids[i]) for i in affected_idxs) if len(affected_idxs) > 1 else ""
                if metadata[OUTPUT_IMPACTED_PIDS] != impacted:
                    raise ValueError("Replay wetland affected parcels disagree with recorded PIDs")
            elif placement.design.family == "grassed":
                if len(affected_idxs) != 1 or any(not math.isfinite(float(metadata[k])) or float(metadata[k]) < 0
                   for k in (OUTPUT_LINEAR_LENGTH, OUTPUT_BUFFER_AREA, OUTPUT_PORTION_TREATED)):
                    raise ValueError("Replay grassed-waterway geometry is invalid")
                if float(metadata[OUTPUT_PORTION_TREATED]) != placement.design.treated[0][1]:
                    raise ValueError("Replay grassed treatment fraction disagrees with design")
            elif placement.design.family == "infield":
                if placement.design.treated != ((c.parcel_index, 1.0),):
                    raise ValueError("Replay in-field treatment must cover its host parcel")
            if placement.cost_usd is None or not math.isfinite(placement.cost_usd) or placement.cost_usd < 0:
                raise ValueError("Replay cost is invalid")
            if placement.recovery_gains is None or any(not 0 <= v <= 1 for v in placement.recovery_gains):
                raise ValueError("Replay AFO recovery gains are invalid")
            if not math.isfinite(placement.recovery_effect_scale) or not 0 <= placement.recovery_effect_scale <= 1:
                raise ValueError("Replay BMP recovery effect scale is invalid")

    def next_placement(self, ctx: Any) -> Optional[PlacementChoice]:
        """Draw an eligible host and CPS using the existing selection policy."""
        return self._selector.next_placement(ctx)

    def next_realization(self, ctx: Any) -> CoupledPlacementRecord | None:
        """Generate the next complete *pre-response* BMP design and efficiency."""
        if self._replay is not None:
            if self._replay_cursor >= len(self._replay.placements):
                return None
            placement = self._replay.placements[self._replay_cursor]
            self._replay_cursor += 1
            return placement
        choice = self.next_placement(ctx)
        if choice is None:
            return None
        efficiencies, failed_flag, scale = sample_bmp_response(ctx, choice.cps)
        design = sample_bmp_design(ctx, choice.parcel_index, choice.cps)
        return CoupledPlacementRecord(
            choice=choice, design=design,
            efficiency_by_pollutant=efficiencies,
            failed=failed_flag, recovery_effect_scale=scale,
        )

    def complete_placement(self, ctx: Any, placement: CoupledPlacementRecord,
                           *, recovery_gains: tuple[float, ...] = ()) -> CoupledPlacementRecord:
        """Draw cost after AFO recovery (or reuse recorded values during replay)."""
        if placement.cost_usd is None:
            cost_area_ha = placement.design.cost_quantity_ha
            cost_length_m = None
            feedlot = placement.choice.cps in ctx.feedlot_bmp_cps
            if feedlot:
                cost_area_ha, cost_length_m = feedlot_bmp_cost_quantities(
                    ctx.afo_inputs, placement.choice.pid, placement.choice.cps
                )
            cost_this = ctx._get_bmp_cost(
                placement.choice.cps, cost_area_ha,
                **({"feedlot": True, "cost_length_m": cost_length_m} if feedlot else {}),
            )
            placement = replace(placement, cost_usd=float(cost_this),
                                recovery_gains=tuple(recovery_gains))
        else:
            if tuple(recovery_gains) != placement.recovery_gains:
                raise ValueError("Replayed AFO recovery gains did not match the scenario definition")
        self.mark_applied(placement.choice)
        self._placements.append(placement)
        self.total_bmp += 1
        self.total_cost += float(placement.cost_usd)
        return placement

    def mark_applied(self, placement: PlacementChoice) -> None:
        self._selector.mark_applied(placement)

    def complete_scenario(self, ctx: Any, scenario_id: int, seed: int) -> CoupledReplayRecord:
        if self._replay is not None and self._replay_cursor != len(self._replay.placements):
            raise ValueError("Replay ended before consuming all scenario placements")
        return CoupledReplayRecord(
            scenario_id=scenario_id, seed=seed,
            parcel_ids_digest=parcel_digest(ctx),
            load_generation_mode=ctx.load_generation_mode,
            placements=tuple(self._placements),
        )
