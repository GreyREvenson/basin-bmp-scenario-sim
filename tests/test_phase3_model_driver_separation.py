"""Phase 3 scientific-model boundary and pre-refactor execution semantics."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pytest

from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.realization import AnnualModelRealization
from basin_bmp_sim.execution.annual.generation import AnnualPlacementGenerator
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from basin_bmp_sim.science.bmp_response.records import BMPResponseInputs
from basin_bmp_sim.outputs.annual_replay import PlacementReplayRecord
from annual_input_fixtures import native_inputs, science_inputs
from test_phase2_scenario_generation import _case


@pytest.mark.parametrize("case", ["mixed_budget", "statistical_multi", "afo_recovery"])
def test_native_model_api_preserves_response_and_replay(case, tmp_path):
    """The driver and file output system are not required to apply a placement.

    Parameters
    ----------
    case : str
        Parametrized combination of inputs and expectations.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    payload, cfg, seed = _case(case, tmp_path)
    inputs = native_inputs(payload)
    ctx = AnnualScientificContext(cfg, inputs.science, logging.getLogger(f"p3.{case}"), seed)
    scientific = AnnualModelRealization.initialize(ctx, ctx.logger)
    initial = scientific.baseline_load_rates.copy()
    np.testing.assert_array_equal(scientific.load_rates, initial)

    placement_ctx = AnnualPlacementContext(cfg, inputs.science, inputs.placement, ctx.logger, seed)
    placement_ctx.rng = ctx.rng
    generator = AnnualPlacementGenerator(placement_ctx, cfg)
    generator.validate_replay(placement_ctx, 1, seed)
    plan = generator.next_realization(placement_ctx)
    assert plan is not None
    assert isinstance(plan, BMPResponseInputs)

    pending = scientific.apply_placement(plan, 1)
    assert pending.bmp_record["cps"] == plan.choice.cps
    assert pending.bmp_record["pid"] == plan.choice.pid
    assert "cost_usd" not in pending.bmp_record  # generator still owns cost

    realized = generator.complete_placement(placement_ctx, plan, recovery_gains=pending.recovery_gains)
    record = scientific.complete_placement(pending)
    assert "cost_usd" not in record  # scientific completion has no economic input
    assert isinstance(realized, PlacementReplayRecord)
    assert realized.cost_usd >= 0.0
    assert generator.total_bmp == 1
    assert all(np.isfinite(values) for reductions in scientific.delivered_reductions.values()
               for values in reductions.values())

    scenario = generator.complete_scenario(placement_ctx, 1, seed)
    assert scenario.placements[0] == realized


def test_context_exposes_sampling_not_fixed_science_services(tmp_path):
    """Only stochastic operations remain on the context; science is called directly.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    ctx = AnnualScientificContext(cfg, science_inputs(payload), logging.getLogger("p3.context"), seed)
    for name in (
        "_simulate_wetland", "_simulate_grassed",
        "_simulate_infield", "_apply_pathway_reduction", "_delivery_coeffs",
    ):
        assert name not in vars(ctx)
        assert not hasattr(ctx, name)
    assert callable(ctx._sample_from_stats)
    assert not hasattr(ctx, "_get_bmp_cost")
    assert not hasattr(ctx, "_sample_parcel_index")
    assert ctx.afo_inputs is None


def test_preparation_requires_parcel_identities(tmp_path):
    """Verify preparation requires parcel identities.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    payload, _, _ = _case("mixed_budget", tmp_path)
    del payload["parcel_ids"]
    with pytest.raises(TypeError, match="parcel_ids"):
        science_inputs(payload)


def test_unsupported_scientific_model_rejected(tmp_path):
    """Verify unsupported scientific model rejected.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    payload["load_generation_mode"] = "not_a_model"
    ctx = AnnualScientificContext(cfg, science_inputs(payload), logging.getLogger("p3.invalid"), seed)
    with pytest.raises(ValueError, match="Unsupported load-generation mode"):
        AnnualModelRealization.initialize(ctx, ctx.logger)
