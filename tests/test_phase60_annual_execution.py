"""Direct annual execution retains scientific and native replay invariants.

The existing Phase 2 and architecture golden fixtures independently check
the numerical results. These tests preserve the domain, state, draw-order
and failure checks that used to be reached through transport adapters.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
import logging

import numpy as np
import pytest

from basin_bmp_sim.execution.annual.coordinator import AnnualRunCoordinator
from basin_bmp_sim.execution.cli import parse_args
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.realization import AnnualModelRealization
from test_phase2_scenario_generation import _case, _capture


def _context(case, output):
    shared, cfg, seed = _case(case, output)
    ctx = AnnualScientificContext(cfg, shared, logging.getLogger("annual.direct"), seed)
    return ctx, cfg, seed


def _run(case, output, *, replay=None):
    ctx, cfg, seed = _context(case, output)
    return AnnualRunCoordinator.start(
        ctx, cfg, ctx.logger, scenario_id=1, seed=seed, replay=replay,
    )


@pytest.mark.parametrize("case", ["mixed_budget", "statistical_multi", "afo_recovery"])
def test_placement_inputs_are_detached_but_draw_order_uses_one_rng(case, tmp_path):
    run = _run(case, tmp_path)
    assert run.model.ctx is run.ctx
    assert run.generator_context is not run.ctx
    assert run.generator_context.rng is run.ctx.rng
    assert run.generator_context.cfg is not run.ctx.cfg
    assert run.generator_context.data is not run.ctx.data
    for name in ("parcel_area_ha", "parcel_perim_m", "selection_source_idxs",
                 "parcel_selection_probs"):
        np.testing.assert_array_equal(getattr(run.generator_context, name), getattr(run.ctx, name))
        assert not np.shares_memory(getattr(run.generator_context, name), getattr(run.ctx, name))
    assert run.generator_context.parcel_up_idxs == run.ctx.parcel_up_idxs
    original_scientific_area = run.ctx.parcel_area_ha.copy()
    run.generator_context.parcel_area_ha[0] += 100.0
    np.testing.assert_array_equal(run.ctx.parcel_area_ha, original_scientific_area)


@pytest.mark.parametrize("case", ["mixed_budget", "statistical_multi", "afo_recovery"])
def test_direct_replay_preserves_outputs_and_export_does_not_draw(case, tmp_path, monkeypatch):
    _, replay = _capture(monkeypatch, tmp_path / "original", case)
    run = _run(case, tmp_path / "replay", replay=replay)
    rows = []
    while (row := run.next_bmp()) is not None:
        rows.append(row)
        assert row.cost_usd == row.bmp_record["cost_usd"]
        assert row.completed_count == len(rows)
        assert row.total_cost_usd == pytest.approx(sum(r.cost_usd for r in rows))
        assert row.delivered_reductions.shape == (len(run.ctx.pollutants), len(run.ctx.outlet_oids))
        assert np.isfinite(row.delivered_reductions).all()
    assert len(rows) == len(replay.placements)
    before = deepcopy(run.ctx.rng.bit_generator.state)
    assert run.completed_replay() == replay
    assert run.completed_replay() == replay
    assert run.next_bmp() is None
    assert run.ctx.rng.bit_generator.state == before


def test_incomplete_replay_cannot_be_published(tmp_path, monkeypatch):
    _, replay = _capture(monkeypatch, tmp_path / "original", "statistical_multi")
    run = _run("statistical_multi", tmp_path / "replay", replay=replay)
    assert len(replay.placements) > 1
    run.next_bmp()
    before = deepcopy(run.ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match="before consuming all"):
        run.completed_replay()
    assert run.ctx.rng.bit_generator.state == before
    while run.next_bmp() is not None:
        pass
    assert run.completed_replay() == replay


@pytest.mark.parametrize("field,value", [("scenario_id", 999), ("seed", 999)])
def test_misidentified_completed_replay_is_rejected(field, value, tmp_path, monkeypatch):
    run = _run("mixed_budget", tmp_path)
    run.next_bmp()
    original = run.generator.complete_scenario
    monkeypatch.setattr(run.generator, "complete_scenario",
                        lambda *args: replace(original(*args), **{field: value}))
    with pytest.raises(ValueError, match="identity or seed mismatch"):
        run.completed_replay()


@pytest.mark.parametrize("phase", ["response", "cost", "accounting"])
def test_partially_failed_run_cannot_resume_or_publish_replay(phase, tmp_path, monkeypatch):
    run = _run("statistical_multi", tmp_path)
    target, method = {
        "response": (run.model, "apply_placement"),
        "cost": (run.generator, "complete_placement"),
        "accounting": (run.model, "complete_placement"),
    }[phase]
    original = getattr(target, method)
    calls = []

    def fail_after_mutation(*args, **kwargs):
        calls.append(phase)
        original(*args, **kwargs)
        raise RuntimeError("injected annual failure")

    monkeypatch.setattr(target, method, fail_after_mutation)
    with pytest.raises(RuntimeError, match="injected annual failure"):
        run.next_bmp()
    before = deepcopy(run.ctx.rng.bit_generator.state)
    with pytest.raises(RuntimeError, match="start a fresh realization"):
        run.next_bmp()
    with pytest.raises(RuntimeError, match="start a fresh realization"):
        run.completed_replay()
    assert calls == [phase]
    assert run.ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("cost", [-1.0, np.nan, np.inf])
def test_invalid_cost_cannot_be_published(cost, tmp_path, monkeypatch):
    run = _run("statistical_multi", tmp_path)
    monkeypatch.setattr(run.generator_context, "_get_bmp_cost", lambda *args, **kwargs: cost)
    with pytest.raises(ValueError, match="cost must be finite and nonnegative"):
        run.next_bmp()
    with pytest.raises(RuntimeError, match="start a fresh realization"):
        run.completed_replay()


@pytest.mark.parametrize("gains", [(np.nan,), (-0.1,), (1.1,)])
def test_invalid_recovery_gains_stop_before_cost(gains, tmp_path, monkeypatch):
    run = _run("afo_recovery", tmp_path)
    original = run.model.apply_placement

    def invalid_recovery(*args):
        pending = original(*args)
        pending.recovery_gains = gains
        return pending

    monkeypatch.setattr(run.model, "apply_placement", invalid_recovery)
    monkeypatch.setattr(run.generator_context, "_get_bmp_cost",
                        lambda *args, **kwargs: pytest.fail("sampled cost after invalid recovery"))
    with pytest.raises(ValueError, match="recovery gains"):
        run.next_bmp()
    with pytest.raises(RuntimeError, match="start a fresh realization"):
        run.completed_replay()


@pytest.mark.parametrize("field,value,message", [
    ("parcel_ids", ["P1", "P1"], "unique nonempty"),
    ("pollutants", ["TN", "TN"], "unique nonempty"),
    ("outlet_oids", [""], "unique nonempty"),
    ("pathway_names", [], "unique nonempty"),
    ("pid_to_index", {"P1": 1}, "index order"),
    ("parcel_area_ha", np.array([-1.0]), "geometry"),
    ("parcel_perim_m", np.array([np.inf]), "geometry"),
    ("parcel_area_ha", np.array([1.0, 2.0]), "geometry"),
    ("parcel_up_idxs", [], "wrong number"),
    ("parcel_up_idxs", [[1]], "invalid parcel index"),
    ("parcel_up_idxs", [[True]], "invalid parcel index"),
    ("parcel_up_idxs", [[0.0]], "invalid parcel index"),
    ("parcel_up_idxs", [[0]], "self-link"),
    ("selection_source_idxs", np.array([1]), "selection indices"),
    ("selection_source_idxs", np.array([0.5]), "selection indices"),
    ("selection_source_idxs", np.array([True]), "selection indices"),
    ("parcel_selection_ids", ["WRONG"], "selection IDs"),
    ("parcel_selection_probs", np.array([-1.0]), "probabilities"),
    ("parcel_selection_probs", np.array([np.nan]), "probabilities"),
    ("parcel_selection_probs", np.array([0.5]), "probabilities"),
    ("bmp_cps", [340, 340], "practice codes"),
    ("bmp_cps", [0], "practice codes"),
    ("bmp_cps", [True], "practice codes"),
    ("bmp_cps", [340.0], "practice codes"),
])
def test_invalid_native_domain_fails_before_any_scientific_draw(field, value, message, tmp_path):
    ctx, cfg, seed = _context("mixed_budget", tmp_path)
    setattr(ctx, field, value)
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match=message):
        AnnualRunCoordinator.start(ctx, cfg, ctx.logger, scenario_id=1, seed=seed)
    assert ctx.rng.bit_generator.state == before


def test_upstream_cycle_fails_before_any_scientific_draw(tmp_path):
    ctx, cfg, seed = _context("mixed_budget", tmp_path)
    ctx.parcel_ids = ["P1", "P2"]
    ctx.pid_to_index = {"P1": 0, "P2": 1}
    ctx.parcel_area_ha = np.array([1.0, 1.0])
    ctx.parcel_perim_m = np.array([100.0, 100.0])
    ctx.parcel_up_idxs = [[1], [0]]
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match="cycle"):
        AnnualRunCoordinator.start(ctx, cfg, ctx.logger, scenario_id=1, seed=seed)
    assert ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("scenario_id,seed", [(0, 42), (-1, 42), (True, 42),
                                              (1, -1), (1, True), (1, 2**64)])
def test_invalid_run_identity_fails_before_any_scientific_draw(scenario_id, seed, tmp_path):
    ctx, cfg, _ = _context("mixed_budget", tmp_path)
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match="invalid integer"):
        AnnualRunCoordinator.start(ctx, cfg, ctx.logger, scenario_id=scenario_id, seed=seed)
    assert ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("field,value", [
    ("baseline_load_rates", np.array([[np.nan, 1.0, 1.0]])),
    ("load_rates", np.array([[np.inf, 1.0, 1.0]])),
    ("load_rates", np.array([[1.0]])),
])
def test_invalid_scientific_state_is_rejected(field, value, tmp_path, monkeypatch):
    ctx, cfg, seed = _context("mixed_budget", tmp_path)
    original = AnnualModelRealization.initialize

    def invalid_state(cls, ctx, logger):
        model = original(ctx, logger)
        setattr(model, field, value)
        return model

    monkeypatch.setattr(AnnualModelRealization, "initialize", classmethod(invalid_state))
    with pytest.raises(ValueError, match="invalid shape or nonfinite"):
        AnnualRunCoordinator.start(ctx, cfg, ctx.logger, scenario_id=1, seed=seed)


def test_signed_scientific_effects_are_preserved(tmp_path):
    ctx, cfg, seed = _context("statistical_multi", tmp_path)
    ctx.bmp_cps = [340]
    ctx.bmp_selection_probs = np.array([1.0])
    ctx.bmp_efficiency_stats = {
        340: [{pathway: {"value": -0.3} for pathway in ctx.pathway_names}
              for _ in ctx.pollutants],
    }
    run = AnnualRunCoordinator.start(ctx, cfg, ctx.logger, scenario_id=1, seed=seed)
    row = run.next_bmp()
    assert row is not None
    assert np.all(run.model.load_rates > run.model.baseline_load_rates)
    assert np.all(row.delivered_reductions < 0)
    replay = run.completed_replay()
    assert all(value == -0.3 for maps in replay.placements[0].efficiency_by_pollutant
               for _, value in maps)


@pytest.mark.parametrize("option", ["backend-selection", "coupled-result", "analysis-config",
                                    "analysis-result", "input-trace-result", "input-ledger-result"])
def test_retired_execution_flags_explain_inventory_evaluator_migration(option, capsys):
    with pytest.raises(SystemExit) as error:
        parse_args(["--" + option, "old-input.json"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "have been retired" in message
    assert "basin-bmp-run" in message
    assert "inventory evaluator" in message
    assert "basin-bmp-report" in message


def test_native_cli_still_accepts_config_and_replay(tmp_path):
    args = parse_args(["annual.yaml", "--seed", "42", "--scenario-replay-dir", str(tmp_path)])
    assert args.config == "annual.yaml"
    assert args.seed == 42
    assert args.scenario_replay_dir == tmp_path
