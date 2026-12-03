"""Direct orchestration of one native annual BMP realization.

The native workflow interleaves physical generation, scientific response and
cost sampling. This coordinator preserves that ordering with ordinary Python
values and one explicit RNG stream. It is an internal annual implementation,
not a model-integration contract or a time-stepping interface.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from basin_bmp_sim.common.validation import integer
from basin_bmp_sim.outputs.annual_records import OUTPUT_COST_USD
from basin_bmp_sim.domain.parcel_graph import validate_acyclic_upstream_map
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from basin_bmp_sim.execution.annual.generation import AnnualPlacementGenerator
from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.realization import AnnualModelRealization


def _is_index(value) -> bool:
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def _upstream_by_pid(ctx, parcels):
    if len(ctx.parcel_up_idxs) != len(parcels):
        raise ValueError("Annual domain upstream connectivity has the wrong number of parcels")
    upstream = {}
    for idx, neighbors in enumerate(ctx.parcel_up_idxs):
        if any(not _is_index(v) or not 0 <= v < len(parcels) for v in neighbors):
            raise ValueError("Annual domain upstream connectivity has an invalid parcel index")
        if idx in neighbors or len(set(neighbors)) != len(neighbors):
            raise ValueError("Annual domain upstream connectivity has a self-link or duplicate")
        upstream[parcels[idx]] = [parcels[i] for i in neighbors]
    return upstream


def _practice_codes(ctx):
    codes = list(ctx.bmp_cps)
    if (not codes or any(not _is_index(v) or v <= 0 for v in codes)
            or len(set(codes)) != len(codes)):
        raise ValueError("Annual domain practice codes must be unique positive integers")
    return set(codes)


def validate_annual_domain(ctx: AnnualScientificContext, generation: AnnualPlacementContext) -> None:
    """Check both domains before a placement index can be used to change scientific state."""
    for name in ("parcel_ids", "outlet_oids", "pollutants", "pathway_names"):
        ids = list(map(str, getattr(ctx, name)))
        if not ids or any(not value for value in ids) or len(set(ids)) != len(ids):
            raise ValueError(f"Annual domain {name} must contain unique nonempty identities")
        if ids != list(map(str, getattr(generation, name))):
            raise ValueError(f"Annual scientific and placement {name} order disagree")
    parcels = list(map(str, ctx.parcel_ids))
    n = len(parcels)
    index = {pid: i for i, pid in enumerate(parcels)}
    for source in (ctx, generation):
        if source.pid_to_index != index or not all(_is_index(v) for v in source.pid_to_index.values()):
            raise ValueError("Annual domain parcel IDs and index order disagree")
    for name in ("parcel_area_ha", "parcel_perim_m"):
        values = np.asarray(getattr(ctx, name), dtype=float)
        if values.shape != (n,) or not np.isfinite(values).all() or np.any(values < 0):
            raise ValueError(f"Annual domain {name} geometry must be finite and nonnegative")
        if not np.array_equal(values, np.asarray(getattr(generation, name), dtype=float)):
            raise ValueError(f"Annual scientific and placement {name} geometry disagree")
    upstream = _upstream_by_pid(ctx, parcels)
    validate_acyclic_upstream_map(upstream)
    # Both contexts normally reference the same prepared, immutable topology.
    if (generation.parcel_up_idxs is not ctx.parcel_up_idxs
            and _upstream_by_pid(generation, parcels) != upstream):
        raise ValueError("Annual scientific and placement upstream connectivity disagree")
    if (generation.load_generation_mode != ctx.load_generation_mode
            or generation.feedlot_bmp_cps != ctx.feedlot_bmp_cps):
        raise ValueError("Annual scientific and placement formulation or feedlot practice codes disagree")

    selection = list(generation.selection_source_idxs)
    ids = list(map(str, generation.parcel_selection_ids))
    if (len(selection) != len(ids)
            or any(not _is_index(v) or not 0 <= v < n for v in selection)
            or len(set(selection)) != len(selection)):
        raise ValueError("Annual domain selection indices are invalid")
    if any(pid != parcels[idx] for pid, idx in zip(ids, selection)):
        raise ValueError("Annual domain selection IDs disagree with their indices")
    probabilities = np.asarray(generation.parcel_selection_probs, dtype=float)
    if (probabilities.shape != (len(selection),) or not np.isfinite(probabilities).all()
            or np.any(probabilities < 0)
            or not np.isclose(probabilities.sum(), 1.0, rtol=0.0, atol=1e-8)):
        raise ValueError("Annual domain selection probabilities must be nonnegative and sum to one")
    selected_codes = _practice_codes(generation)
    if not selected_codes.issubset(_practice_codes(ctx)):
        raise ValueError("Annual placement practice codes must be configured in the scientific model")
    weights = np.asarray(generation.bmp_selection_probs, dtype=float)
    if (weights.shape != (len(selected_codes),) or not np.isfinite(weights).all()
            or np.any(weights < 0) or not np.any(weights > 0)):
        raise ValueError("Annual BMP selection weights must match practice codes and have positive total weight")


@dataclass(frozen=True)
class CompletedBMPResponse:
    """One completed native placement and its cumulative scientific effects."""

    cps: int
    parcel_index: int
    cost_usd: float
    completed_count: int
    total_cost_usd: float
    delivered_reductions: np.ndarray
    bmp_record: dict


@dataclass
class AnnualRunCoordinator:
    """An initialized native annual run with explicit scientific ownership.

    This object owns no executable, process or open file. Its worker owns the
    run lifetime. Once any placement fails, the run cannot be advanced or
    published as a completed replay; a fresh realization is required.
    """

    ctx: AnnualScientificContext
    generator_context: AnnualPlacementContext
    model: AnnualModelRealization
    generator: AnnualPlacementGenerator
    scenario_id: int
    seed: int
    _exhausted: bool = False
    _failed: bool = False

    @classmethod
    def start(
        cls, ctx: AnnualScientificContext, generation: AnnualPlacementContext, cfg, logger,
        *, scenario_id: int, seed: int, replay: AnnualReplayRecord | None = None,
    ) -> AnnualRunCoordinator:
        """Prepare native science and placement state without transport wrappers."""
        integer(scenario_id, "scenario_id", low=1)
        integer(seed, "worker seed", low=0, high=2**64 - 1)
        validate_annual_domain(ctx, generation)
        # Shared deliberately: the historical native sequence crosses science,
        # physical placement and cost in a specified order within a realization.
        generation.rng = ctx.rng
        model = AnnualModelRealization.initialize(ctx, logger)
        generator = AnnualPlacementGenerator(generation, cfg, replay=replay)
        generator.validate_replay(generation, scenario_id, seed)
        run = cls(ctx, generation, model, generator, scenario_id, seed)
        run._validate_scientific_state()
        return run

    def _validate_scientific_state(self) -> None:
        shape = (len(self.ctx.parcel_ids), len(self.ctx.pollutants))
        for name in ("baseline_load_rates", "load_rates"):
            values = np.asarray(getattr(self.model, name), dtype=float)
            if values.shape != shape or not np.isfinite(values).all():
                raise ValueError(f"Annual scientific {name} has invalid shape or nonfinite values")

    def _require_usable(self) -> None:
        if self._failed:
            raise RuntimeError("Annual run failed; start a fresh realization before continuing")

    def next_bmp(self) -> CompletedBMPResponse | None:
        """Complete selection, response, recovery, cost and mass accounting once."""
        self._require_usable()
        if self._exhausted:
            return None
        try:
            request = self.generator.next_realization(self.generator_context)
            if request is None:
                self._exhausted = True
                return None
            # The request contains physical design and response draws. Recovery
            # can consume science draws before the cost operation consumes its
            # draws; accounting then uses the completed scientific response.
            pending = self.model.apply_placement(request, self.scenario_id)
            gains = tuple(pending.recovery_gains)
            if any(not np.isfinite(v) or not 0 <= v <= 1 for v in gains):
                raise ValueError("Annual recovery gains must be finite values in [0, 1]")
            completed = self.generator.complete_placement(
                self.generator_context, request, recovery_gains=gains,
            )
            cost = float(completed.cost_usd)
            if not np.isfinite(cost) or cost < 0:
                raise ValueError("Annual placement cost must be finite and nonnegative")
            # Preserve the native output field order. Scientific completion
            # itself does not require cost; only the native output joins it.
            pending.bmp_record[OUTPUT_COST_USD] = cost
            record = self.model.complete_placement(pending)
            self._validate_scientific_state()
            delivered = np.asarray([
                [self.model.delivered_reductions[p][oid] for oid in self.ctx.outlet_oids]
                for p in self.ctx.pollutants
            ], dtype=float)
            if not np.isfinite(delivered).all():
                raise ValueError("Annual delivered effects contain nonfinite values")
            return CompletedBMPResponse(
                cps=completed.choice.cps, parcel_index=completed.choice.parcel_index,
                cost_usd=cost, completed_count=self.generator.total_bmp,
                total_cost_usd=float(self.generator.total_cost),
                delivered_reductions=delivered, bmp_record=record,
            )
        except BaseException:
            self._failed = True
            raise

    def completed_replay(self) -> AnnualReplayRecord:
        """Collect completed choices and scientific draws without resampling."""
        self._require_usable()
        replay = self.generator.complete_scenario(
            self.generator_context, self.scenario_id, self.seed,
        )
        if replay.scenario_id != self.scenario_id or replay.seed != self.seed:
            raise ValueError("Annual replay identity or seed mismatch")
        return replay
