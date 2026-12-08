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
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from annual_input_fixtures import native_inputs
from test_phase2_scenario_generation import _case, _capture


def _context(case, output):
    """Prepare the scientific and placement contexts for the test.

    Parameters
    ----------
    case : object
        Parametrized combination of inputs and expectations.
    output : pathlib.Path
        Path used for the output fixture or test output.

    Returns
    -------
    tuple
        Fixture values in the order ``ctx``, ``placement``, ``cfg``, ``seed``.
    """
    shared, cfg, seed = _case(case, output)
    inputs = native_inputs(shared)
    logger = logging.getLogger("annual.direct")
    ctx = AnnualScientificContext(cfg, inputs.science, logger, seed)
    placement = AnnualPlacementContext(cfg, inputs.science, inputs.placement, logger, seed)
    return ctx, placement, cfg, seed


def _run(case, output, *, replay=None):
    """Execute the configured synthetic model or evaluator test case.

    Parameters
    ----------
    case : object
        Parametrized combination of inputs and expectations.
    output : pathlib.Path
        Path used for the output fixture or test output.
    replay : object, optional
        Replay supplied by the fixture or patched caller. Defaults to ``None``.

    Returns
    -------
    object
        Result of the fixture call to ``AnnualRunCoordinator.start``.
    """
    ctx, placement, cfg, seed = _context(case, output)
    return AnnualRunCoordinator.start(
        ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed, replay=replay,
    )


@pytest.mark.parametrize("case", ["mixed_budget", "statistical_multi", "afo_recovery"])
def test_placement_inputs_are_detached_but_draw_order_uses_one_rng(case, tmp_path):
    """Verify placement inputs are detached but draw order uses one RNG.

    Parameters
    ----------
    case : str
        Parametrized combination of inputs and expectations.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    run = _run(case, tmp_path)
    assert run.model.ctx is run.ctx
    assert run.generator_context is not run.ctx
    assert run.generator_context.rng is run.ctx.rng
    assert run.generator_context.cfg is not run.ctx.cfg
    for name in ("data", "selection_source_idxs", "parcel_selection_probs", "bmp_selection_probs"):
        assert not hasattr(run.ctx, name)
    for name in ("parcel_area_ha", "parcel_perim_m"):
        np.testing.assert_array_equal(getattr(run.generator_context, name), getattr(run.ctx, name))
        assert not np.shares_memory(getattr(run.generator_context, name), getattr(run.ctx, name))
    assert run.generator_context.parcel_up_idxs == run.ctx.parcel_up_idxs
    original_scientific_area = np.array(run.ctx.parcel_area_ha, copy=True)
    run.generator_context.parcel_area_ha[0] += 100.0
    np.testing.assert_array_equal(run.ctx.parcel_area_ha, original_scientific_area)


@pytest.mark.parametrize("case", ["mixed_budget", "statistical_multi", "afo_recovery"])
def test_direct_replay_preserves_outputs_and_export_does_not_draw(case, tmp_path, monkeypatch):
    """Verify direct replay preserves outputs and export does not draw.

    Parameters
    ----------
    case : str
        Parametrized combination of inputs and expectations.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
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
    """Verify incomplete replay cannot be published.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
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
    """Verify misidentified completed replay is rejected.

    Parameters
    ----------
    field : str
        Input field whose value or validation is being exercised.
    value : int
        Candidate value supplied to the behavior under test.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    run = _run("mixed_budget", tmp_path)
    run.next_bmp()
    original = run.generator.complete_scenario
    monkeypatch.setattr(run.generator, "complete_scenario",
                        lambda *args: replace(original(*args), **{field: value}))
    with pytest.raises(ValueError, match="identity or seed mismatch"):
        run.completed_replay()


@pytest.mark.parametrize("phase", ["response", "cost", "accounting"])
def test_partially_failed_run_cannot_resume_or_publish_replay(phase, tmp_path, monkeypatch):
    """Verify partially failed run cannot resume or publish replay.

    Parameters
    ----------
    phase : str
        Phase selected by the parameterized test.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    run = _run("statistical_multi", tmp_path)
    target, method = {
        "response": (run.model, "apply_placement"),
        "cost": (run.generator, "complete_placement"),
        "accounting": (run.model, "complete_placement"),
    }[phase]
    original = getattr(target, method)
    calls = []

    def fail_after_mutation(*args, **kwargs):
        """Raise after a scientific update to test coordinator failure cleanup.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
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
    """Verify invalid cost cannot be published.

    Parameters
    ----------
    cost : object
        Cost selected by the parameterized test.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    run = _run("statistical_multi", tmp_path)
    monkeypatch.setattr(run.generator_context, "_get_bmp_cost", lambda *args, **kwargs: cost)
    with pytest.raises(ValueError, match="cost must be finite and nonnegative"):
        run.next_bmp()
    with pytest.raises(RuntimeError, match="start a fresh realization"):
        run.completed_replay()


@pytest.mark.parametrize("gains", [(np.nan,), (-0.1,), (1.1,)])
def test_invalid_recovery_gains_stop_before_cost(gains, tmp_path, monkeypatch):
    """Verify invalid recovery gains stop before cost.

    Parameters
    ----------
    gains : tuple
        Gains selected by the parameterized test.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    run = _run("afo_recovery", tmp_path)
    original = run.model.apply_placement

    def invalid_recovery(*args):
        """Replace prepared manure-recovery gains with the invalid test values.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.

        Returns
        -------
        object
            Constructed or selected ``pending`` fixture value.
        """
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
    """Verify invalid native domain fails before any scientific draw.

    Parameters
    ----------
    field : str
        Input field whose value or validation is being exercised.
    value : dict or list or numpy.ndarray
        Candidate value supplied to the behavior under test.
    message : str
        Diagnostic message or expected error text for the test case.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    ctx, placement, cfg, seed = _context("mixed_budget", tmp_path)
    placement_fields = {"selection_source_idxs", "parcel_selection_ids", "parcel_selection_probs", "bmp_cps"}
    setattr(placement if field in placement_fields else ctx, field, value)
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match=message):
        AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed)
    assert ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("field,value,message", [
    ("pollutants", ("TP", "TN", "TSS"), "pollutants order"),
    ("parcel_area_ha", (1.1,), "geometry disagree"),
    ("bmp_cps", (777,), "configured in the scientific model"),
    ("bmp_selection_probs", (0.5,), "weights must match"),
])
def test_mismatched_prepared_domains_fail_before_drawing(field, value, message, tmp_path):
    """Verify mismatched prepared domains fail before drawing.

    Parameters
    ----------
    field : str
        Input field whose value or validation is being exercised.
    value : tuple
        Candidate value supplied to the behavior under test.
    message : str
        Diagnostic message or expected error text for the test case.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    ctx, placement, cfg, seed = _context("mixed_budget", tmp_path)
    setattr(placement, field, value)
    initial = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match=message):
        AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed)
    assert ctx.rng.bit_generator.state == initial


def test_upstream_cycle_fails_before_any_scientific_draw(tmp_path):
    """Verify upstream cycle fails before any scientific draw.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    ctx, placement, cfg, seed = _context("mixed_budget", tmp_path)
    for domain in (ctx, placement):
        domain.parcel_ids = ("P1", "P2")
        domain.pid_to_index = {"P1": 0, "P2": 1}
        domain.parcel_area_ha = np.ones(2)
        domain.parcel_perim_m = np.ones(2)
        domain.parcel_up_idxs = ((1,), (0,))
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match="cycle"):
        AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed)
    assert ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("scenario_id,seed", [(0, 42), (-1, 42), (True, 42),
                                              (1, -1), (1, True), (1, 2**64)])
def test_invalid_run_identity_fails_before_any_scientific_draw(scenario_id, seed, tmp_path):
    """Verify invalid run identity fails before any scientific draw.

    Parameters
    ----------
    scenario_id : object
        Identifier of the native annual realization.
    seed : object
        Seed selecting the reproducible random sequence.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    ctx, placement, cfg, _ = _context("mixed_budget", tmp_path)
    before = deepcopy(ctx.rng.bit_generator.state)
    with pytest.raises(ValueError, match="invalid integer"):
        AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=scenario_id, seed=seed)
    assert ctx.rng.bit_generator.state == before


@pytest.mark.parametrize("field,value", [
    ("baseline_load_rates", np.array([[np.nan, 1.0, 1.0]])),
    ("load_rates", np.array([[np.inf, 1.0, 1.0]])),
    ("load_rates", np.array([[1.0]])),
])
def test_invalid_scientific_state_is_rejected(field, value, tmp_path, monkeypatch):
    """Verify invalid scientific state is rejected.

    Parameters
    ----------
    field : str
        Input field whose value or validation is being exercised.
    value : numpy.ndarray
        Candidate value supplied to the behavior under test.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    ctx, placement, cfg, seed = _context("mixed_budget", tmp_path)
    original = AnnualModelRealization.initialize

    def invalid_state(cls, ctx, logger):
        """Alter a scientific state field before coordinator validation.

        Parameters
        ----------
        cls : type
            Annual model class receiving the patched classmethod call.
        ctx : object
            Ctx supplied by the fixture or patched caller.
        logger : object
            Logger or logger double used to record diagnostic messages.

        Returns
        -------
        object
            Constructed or selected ``model`` fixture value.
        """
        model = original(ctx, logger)
        setattr(model, field, value)
        return model

    monkeypatch.setattr(AnnualModelRealization, "initialize", classmethod(invalid_state))
    with pytest.raises(ValueError, match="invalid shape or nonfinite"):
        AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed)


def test_signed_scientific_effects_are_preserved(tmp_path):
    """Verify signed scientific effects are preserved.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    ctx, placement, cfg, seed = _context("statistical_multi", tmp_path)
    placement.bmp_cps = [340]
    placement.bmp_selection_probs = np.array([1.0])
    placement.bmp_efficiency_stats = {
        340: [{pathway: {"value": -0.3} for pathway in ctx.pathway_names}
              for _ in ctx.pollutants],
    }
    run = AnnualRunCoordinator.start(ctx, placement, cfg, ctx.logger, scenario_id=1, seed=seed)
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
    """Verify retired execution flags explain inventory evaluator migration.

    Parameters
    ----------
    option : str
        Option selected by the parameterized test.
    capsys : pytest.CaptureFixture
        Fixture capturing standard output and standard error.
    """
    with pytest.raises(SystemExit) as error:
        parse_args(["--" + option, "old-input.json"])
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "have been retired" in message
    assert "basin-bmp-run" in message
    assert "inventory evaluator" in message
    assert "basin-bmp-report" in message


def test_native_cli_still_accepts_config_and_replay(tmp_path):
    """Verify native CLI still accepts config and replay.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    args = parse_args(["annual.yaml", "--seed", "42", "--scenario-replay-dir", str(tmp_path)])
    assert args.config == "annual.yaml"
    assert args.seed == 42
    assert args.scenario_replay_dir == tmp_path
