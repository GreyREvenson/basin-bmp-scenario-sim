"""Input ownership and lightweight numeric validation regression checks."""
from __future__ import annotations

import ast
import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.bmp_generation.selection import _get_bmp_selection_probs
from basin_bmp_sim.config.bmp_loading import load_bmp_selection_probabilities
from basin_bmp_sim.domain.statistics_validation import (
    validate_named_parameter_stats, validate_numeric_distribution_rows,
)
import basin_bmp_sim.execution.annual.runner as annual_runner
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from test_phase2_scenario_generation import _case
from test_serial_stacking_live import _minimal_cfg, _minimal_data


@pytest.mark.parametrize("field", ["cfg", "rng", "logger"])
def test_worker_payload_cannot_replace_local_fields(tmp_path, field):
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    payload[field] = object()
    with pytest.raises(ValueError, match=field):
        AnnualScientificContext(cfg, payload, logging.getLogger(__name__), seed)


def test_worker_payload_cannot_install_methods_or_realization_state(tmp_path):
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    payload["_sample_from_stats"] = None
    payload["current_pathway_load_rates"] = np.ones((1, 1, 1))
    ctx = AnnualScientificContext(cfg, payload, logging.getLogger(__name__), seed)
    assert callable(ctx._sample_from_stats)
    assert not hasattr(ctx, "current_pathway_load_rates")
    assert ctx.cfg is cfg
    generator = AnnualPlacementContext(ctx, seed)
    assert generator.rng is not ctx.rng
    assert generator.afo_inputs is None
    assert generator.parcel_ids is not ctx.parcel_ids
    assert not hasattr(ctx, "_get_bmp_cost")
    assert not hasattr(ctx, "_sample_parcel_index")
    assert callable(generator._get_bmp_cost)


def test_preparation_does_not_own_rng_or_read_explicit_csv(tmp_path):
    path = tmp_path / "selection.csv"
    # Reversed CPS ordering is significant to reproducibility.
    pd.DataFrame({"cps": [329, 340], "probability": [3., 1.]}).to_csv(path, index=False)
    logger = logging.getLogger(__name__)
    cfg = {**_minimal_cfg(), "bmp_sel": str(path)}
    data = _minimal_data()
    data["cps"] = [340, 329]
    data["bmp_selection_table"] = load_bmp_selection_probabilities(path, data["cps"], logger)
    path.unlink()
    prepared = PreparedAnnualInputs(cfg, data, logger)
    assert not hasattr(prepared, "rng")
    assert not hasattr(prepared, "_sample_from_stats")
    assert prepared.bmp_cps == [329, 340]
    np.testing.assert_array_equal(prepared.bmp_selection_probs, [.75, .25])
    assert _get_bmp_selection_probs(prepared) is data["bmp_selection_table"]
    del data["bmp_selection_table"]
    with pytest.raises(ValueError, match="validated bmp_selection_table"):
        PreparedAnnualInputs(cfg, data, logger)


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
    for name in ("_ScenarioContext", "_simulate_wetland", "_get_bmp_cost",
                 "_sample_from_stats", "_removed_mass_by_parcel_kg"):
        assert not hasattr(annual_runner, name)
    package = Path(__file__).resolve().parents[1] / "src" / "basin_bmp_sim"
    tree = ast.parse((package / "bmp/sampling/selection.py").read_text(encoding="utf-8"))
    assert not any(isinstance(node, ast.ImportFrom) and
                   (node.module or "").startswith("basin_bmp_sim.config")
                   for node in ast.walk(tree))
