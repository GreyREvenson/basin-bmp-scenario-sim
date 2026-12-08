"""Input ownership and lightweight numeric validation regression checks."""
from __future__ import annotations

import ast
from dataclasses import replace
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.bmp_generation.annual_inputs import PreparedPlacementInputs
from basin_bmp_sim.bmp_generation.costs import feedlot_bmp_cost_quantities
from basin_bmp_sim.config.annual.strategy import load_bmp_selection_probabilities
from basin_bmp_sim.common.statistics_validation import (
    validate_named_parameter_stats, validate_numeric_distribution_rows,
)
import basin_bmp_sim.execution.annual.runner as annual_runner
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from annual_input_fixtures import native_inputs, science_inputs
from test_phase2_scenario_generation import _case
from test_serial_stacking_live import _minimal_cfg, _minimal_data


@pytest.mark.parametrize("field", ["cfg", "rng", "logger", "_sample_from_stats", "response_state", "current_pathway_load_rates"])
def test_prepared_record_cannot_install_worker_fields(tmp_path, field):
    """Verify prepared record cannot install worker fields.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    field : str
        Input field whose value or validation is being exercised.
    """
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    prepared = science_inputs(payload)
    with pytest.raises(TypeError, match=field):
        replace(prepared, **{field: object()})
    with pytest.raises(TypeError, match="PreparedAnnualInputs"):
        AnnualScientificContext(cfg, {**payload, field: object()}, logging.getLogger(__name__), seed)


def test_worker_contexts_own_their_state(tmp_path):
    """Verify worker contexts own their state.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    prepared = native_inputs(payload)
    logger = logging.getLogger(__name__)
    ctx = AnnualScientificContext(cfg, prepared.science, logger, seed)
    generator = AnnualPlacementContext(cfg, prepared.science, prepared.placement, logger, seed)
    assert callable(ctx._sample_from_stats)
    assert ctx.logger is logger
    assert not hasattr(ctx, "response_state")
    assert not hasattr(ctx, "current_pathway_load_rates")
    assert generator.rng is not ctx.rng
    assert not hasattr(ctx, "_get_bmp_cost")
    assert not hasattr(ctx, "_sample_parcel_index")
    assert callable(generator._get_bmp_cost)


def test_preparation_does_not_own_rng_or_read_explicit_csv(tmp_path):
    """Verify preparation does not own RNG or read explicit CSV.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    path = tmp_path / "selection.csv"
    # Reversed CPS ordering is significant to reproducibility.
    pd.DataFrame({"cps": [329, 340], "probability": [3., 1.]}).to_csv(path, index=False)
    logger = logging.getLogger(__name__)
    cfg = {**_minimal_cfg(), "bmp_sel": str(path)}
    data = _minimal_data()
    data["cps"] = [340, 329]
    data["bmp_selection_table"] = load_bmp_selection_probabilities(path, data["cps"], logger)
    path.unlink()
    science = PreparedAnnualInputs.from_loaded(cfg, data, logger)
    placement = PreparedPlacementInputs.from_loaded(cfg, data, science.pid_to_index, logger)
    for prepared in (science, placement):
        assert not hasattr(prepared, "rng")
        assert not hasattr(prepared, "_sample_from_stats")
        assert not hasattr(prepared, "data")
    assert placement.bmp_cps == (329, 340)
    np.testing.assert_array_equal(placement.bmp_selection_probs, [.75, .25])
    assert not hasattr(science, "bmp_selection_probs")
    assert not hasattr(placement, "pollutant_load_rate_stats")
    data["bmp_selection_table"].loc[:, "probability"] = 0.5
    np.testing.assert_array_equal(placement.bmp_selection_probs, [.75, .25])
    del data["bmp_selection_table"]
    with pytest.raises(ValueError, match="validated bmp_selection_table"):
        PreparedPlacementInputs.from_loaded(cfg, data, science.pid_to_index, logger)


def test_feedlot_cost_dimensions_are_owned_by_placement():
    """Verify feedlot cost dimensions are owned by placement."""
    logger = logging.getLogger(__name__)
    cfg = _minimal_cfg()
    data = _minimal_data()
    data["afo_inputs"] = {
        "operations": [{"afo_id": "A1", "pid": "P1", "feedlot_area_ha": 0.9}],
        "animals": [{"afo_id": "A1", "count": 12}],
        "feedlot_cost_dimensions": {("A1", 340): {"cost_area_ha": 0.3, "cost_length_m": 27.0}},
    }
    science = PreparedAnnualInputs.from_loaded(cfg, data, logger)
    placement = PreparedPlacementInputs.from_loaded(cfg, data, science.pid_to_index, logger)
    assert "feedlot_cost_dimensions" not in science.afo_inputs
    assert science.afo_inputs["animals"] == data["afo_inputs"]["animals"]
    assert "animals" not in placement.afo_cost_inputs
    data["afo_inputs"]["feedlot_cost_dimensions"][("A1", 340)]["cost_length_m"] = 999.0
    generator = AnnualPlacementContext(cfg, science, placement, logger, seed=1)
    assert feedlot_bmp_cost_quantities(generator.afo_inputs, "P1", 340) == (0.3, 27.0)


@pytest.mark.parametrize("stats,pattern", [
    ({"value": 3.0}, None),
    ({"mean": 2., "sd": 1.}, None),
    ({"min": 1., "p50": 2., "max": 3.}, None),
    ({"mean": 2., "sd": -1.}, "sd must be >= 0"),
    ({"min": 1., "max": 3., "p50": 4.}, "not monotonic"),
    ({"min": 1.}, "both min and max"),
    ({"value": 1., "mean": 1., "sd": 0.}, "mixes fixed value"),
])
def test_named_and_table_validation_agree(stats, pattern):
    """Verify named and table validation agree.

    Parameters
    ----------
    stats : dict
        Fixed or stochastic specification used by the sampling fixture.
    pattern : None or str
        Pattern used to match the expected diagnostic.
    """
    wide = {f"count_{key}": val for key, val in stats.items()}
    if pattern:
        with pytest.raises(ValueError, match=pattern):
            validate_named_parameter_stats(wide, "count", "animal")
        with pytest.raises(ValueError, match=pattern):
            validate_numeric_distribution_rows(pd.DataFrame([stats]), "animal")
    else:
        assert validate_named_parameter_stats(wide, "count", "animal") == stats
        validate_numeric_distribution_rows(pd.DataFrame([stats]), "animal")


def test_driver_is_not_a_science_reexport_surface():
    """Verify driver is not a science reexport surface."""
    for name in ("_ScenarioContext", "_simulate_wetland", "_get_bmp_cost",
                 "_sample_from_stats", "_removed_mass_by_parcel_kg"):
        assert not hasattr(annual_runner, name)


def test_practice_eligibility_uses_prepared_inputs_without_configuration_imports():
    """Verify practice eligibility uses prepared inputs without configuration imports."""
    package = Path(__file__).resolve().parents[1] / "src" / "basin_bmp_sim"
    tree = ast.parse((package / "bmp_generation/eligibility.py").read_text(encoding="utf-8"))
    assert not any(isinstance(node, ast.ImportFrom) and
                   (node.module or "").startswith("basin_bmp_sim.config")
                   for node in ast.walk(tree))
