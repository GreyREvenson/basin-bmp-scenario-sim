"""Regression tests for cost units."""

import math
import pandas as pd

from basin_bmp_sim.bmp_generation.costs import _get_bmp_cost
from basin_bmp_sim.bmp_generation.costs import _estimate_costs_for_probabilities
from basin_bmp_sim.common.columns import COL_CPS, COL_COST_COMPONENT, COL_PROBABILITY, COL_UNIT
from basin_bmp_sim.config.keys import CFG_BUFFER_DEPTH_FT
from basin_bmp_sim.domain.annual_input_keys import (
    DATA_AVG_AREA_HA,
    DATA_AVG_PERIM_M,
    DATA_BMP_COST,
    DATA_CPS,
)


class DummyLogger:
    """Test double implementing Dummy Logger."""
    def log(self, *args, **kwargs):
        """Accept a log message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass

    def debug(self, *args, **kwargs):
        """Accept a debug-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass

    def verbose(self, *args, **kwargs):
        """Accept a verbose-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass

    def info(self, *args, **kwargs):
        """Accept a info-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass

    def warning(self, *args, **kwargs):
        """Accept a warning-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass

    def error(self, *args, **kwargs):
        """Accept a error-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        pass


class DummyModel:
    """Test double implementing Dummy Model."""
    def __init__(self, bmp_cost_df, *, avg_area_ha=2.0, avg_perim_m=100.0, buffer_depth_ft=35.0):
        """Initialize the test double and its stored inputs.

        Parameters
        ----------
        bmp_cost_df : object
            Bmp cost df supplied by the fixture or patched caller.
        avg_area_ha : float, optional
            Avg area ha supplied by the fixture or patched caller. Defaults to ``2.0``.
        avg_perim_m : float, optional
            Avg perim m supplied by the fixture or patched caller. Defaults to
            ``100.0``.
        buffer_depth_ft : float, optional
            Buffer depth ft supplied by the fixture or patched caller. Defaults to
            ``35.0``.
        """
        self.logger = DummyLogger()
        self.cfg = {
            CFG_BUFFER_DEPTH_FT: buffer_depth_ft,
        }
        self.data = {
            DATA_BMP_COST: bmp_cost_df,
            DATA_AVG_AREA_HA: float(avg_area_ha),
            DATA_AVG_PERIM_M: float(avg_perim_m),
            DATA_CPS: sorted(pd.to_numeric(bmp_cost_df[COL_CPS]).astype(int).unique().tolist()),
        }

    def _sample_from_stats(self, stats, kind=None):
        """Sample from stats for this regression.

        Parameters
        ----------
        stats : object
            Fixed or stochastic specification used by the sampling fixture.
        kind : str or None, optional
            Variant of the synthetic input or operation to exercise. Defaults to
            ``None``.

        Returns
        -------
        float
            Result of the fixture call to ``float``.
        """
        if "value" in stats:
            return float(stats["value"])
        if "p50" in stats:
            return float(stats["p50"])
        if "mean" in stats:
            return float(stats["mean"])
        raise AssertionError(f"Unexpected stats for deterministic test: {stats}")

    def _select_cost_rate_median(self, row, cps=None):
        """Delegate median cost-rate selection through the test model.

        Parameters
        ----------
        row : object
            Row supplied by the fixture or patched caller.
        cps : int or None, optional
            Conservation practice code selected for the test. Defaults to ``None``.

        Returns
        -------
        object
            Result of the fixture call to ``_select_cost_rate_median``.
        """
        from basin_bmp_sim.bmp_generation.costs import _select_cost_rate_median
        return _select_cost_rate_median(self, row, cps=cps)


def test_get_bmp_cost_uses_canonical_area_unit_without_conversion_error():
    """Verify get BMP cost uses canonical area unit without conversion error."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_UNIT: "usd/ha",
                "value": 100.0,
            }
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=340, quantity=2.0)

    assert math.isclose(total, 200.0, rel_tol=0.0, abs_tol=1e-9)


def test_get_bmp_cost_uses_canonical_project_unit_without_area_scaling():
    """Verify get BMP cost uses canonical project unit without area scaling."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 590,
                COL_UNIT: "usd/project",
                "value": 750.0,
            }
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=590, quantity=5.0)

    assert math.isclose(total, 750.0, rel_tol=0.0, abs_tol=1e-9)


def test_get_bmp_cost_sums_all_component_rows_for_each_placement():
    """Verify get BMP cost sums all component rows for each placement."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_COST_COMPONENT: "seed",
                COL_UNIT: "usd/ha",
                "value": 50.0,
            },
            {
                COL_CPS: 340,
                COL_COST_COMPONENT: "establishment",
                COL_UNIT: "usd/ha",
                "value": 40.0,
            },
            {
                COL_CPS: 340,
                COL_COST_COMPONENT: "termination",
                COL_UNIT: "usd/ha",
                "value": 30.0,
            },
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=340, quantity=2.0)

    assert math.isclose(total, 240.0, rel_tol=0.0, abs_tol=1e-9)


def test_get_bmp_cost_resamples_each_component_for_each_bmp_placement():
    """Verify get BMP cost resamples each component for each BMP placement."""
    df = pd.DataFrame(
        [
            {COL_CPS: 340, COL_COST_COMPONENT: "seed", COL_UNIT: "usd/ha", "p50": 50.0},
            {COL_CPS: 340, COL_COST_COMPONENT: "establishment", COL_UNIT: "usd/ha", "p50": 40.0},
            {COL_CPS: 340, COL_COST_COMPONENT: "termination", COL_UNIT: "usd/ha", "p50": 30.0},
        ]
    )
    model = DummyModel(df)
    draws = iter([51.0, 41.0, 31.0, 61.0, 46.0, 36.0])
    call_count = {"n": 0}

    def sample_from_stats(stats, kind=None):
        """Sample from stats for this regression.

        Parameters
        ----------
        stats : object
            Fixed or stochastic specification used by the sampling fixture.
        kind : str or None, optional
            Variant of the synthetic input or operation to exercise. Defaults to
            ``None``.

        Returns
        -------
        object
            Result of the fixture call to ``next``.
        """
        call_count["n"] += 1
        return next(draws)

    model._sample_from_stats = sample_from_stats

    first = _get_bmp_cost(model, cps=340, quantity=1.0)
    second = _get_bmp_cost(model, cps=340, quantity=1.0)

    assert math.isclose(first, 123.0, rel_tol=0.0, abs_tol=1e-9)
    assert math.isclose(second, 143.0, rel_tol=0.0, abs_tol=1e-9)
    assert call_count["n"] == 6


def test_get_bmp_cost_sums_mixed_area_and_project_components():
    """Verify get BMP cost sums mixed area and project components."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 656,
                COL_COST_COMPONENT: "mobilization",
                COL_UNIT: "usd/project",
                "value": 1000.0,
            },
            {
                COL_CPS: 656,
                COL_COST_COMPONENT: "earthwork",
                COL_UNIT: "usd/ha",
                "value": 20000.0,
            },
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=656, quantity=0.5)

    assert math.isclose(total, 11000.0, rel_tol=0.0, abs_tol=1e-9)


def test_get_bmp_cost_uses_buffer_length_conversion_for_usd_per_m():
    """Verify get BMP cost uses buffer length conversion for USD per m."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 412,
                COL_UNIT: "usd/m",
                "value": 10.0,
            }
        ]
    )
    model = DummyModel(df, buffer_depth_ft=35.0)

    total = _get_bmp_cost(model, cps=412, quantity=1.0)

    depth_m = 35.0 * 0.3048
    expected_length_m = 10000.0 / depth_m
    expected_total = 10.0 * expected_length_m

    assert math.isclose(total, expected_total, rel_tol=0.0, abs_tol=1e-9)


def test_get_bmp_cost_selection_fallback_uses_average_area_for_area_units_when_quantity_nonpositive():
    """Verify get BMP cost selection fallback uses average area for area units when quantity nonpositive."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_UNIT: "usd/ha",
                "value": 100.0,
            }
        ]
    )
    model = DummyModel(df, avg_area_ha=3.5)

    total = _get_bmp_cost(model, cps=340, quantity=0.0)

    assert math.isclose(total, 350.0, rel_tol=0.0, abs_tol=1e-9)


def test_estimate_costs_for_probabilities_prefers_lower_total_cost():
    """Verify estimate costs for probabilities prefers lower total cost."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_UNIT: "usd/ha",
                "value": 100.0,
            },
            {
                COL_CPS: 590,
                COL_UNIT: "usd/project",
                "value": 500.0,
            },
        ]
    )
    model = DummyModel(df, avg_area_ha=2.0)

    probs = _estimate_costs_for_probabilities(model)

    prob_by_cps = {
        int(row[COL_CPS]): float(row[COL_PROBABILITY])
        for _, row in probs.iterrows()
    }

    assert prob_by_cps[340] > prob_by_cps[590]
    assert math.isclose(sum(prob_by_cps.values()), 1.0, rel_tol=0.0, abs_tol=1e-12)


def test_estimate_costs_for_probabilities_uses_representative_total_cost_for_area_units():
    """Verify estimate costs for probabilities uses representative total cost for area units."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_UNIT: "usd/ha",
                "value": 100.0,
            },
            {
                COL_CPS: 329,
                COL_UNIT: "usd/ha",
                "value": 200.0,
            },
        ]
    )
    model = DummyModel(df, avg_area_ha=2.0)

    probs = _estimate_costs_for_probabilities(model)

    prob_by_cps = {
        int(row[COL_CPS]): float(row[COL_PROBABILITY])
        for _, row in probs.iterrows()
    }

    assert prob_by_cps[340] > prob_by_cps[329]
    assert math.isclose(sum(prob_by_cps.values()), 1.0, rel_tol=0.0, abs_tol=1e-12)


def test_estimate_costs_for_probabilities_sums_component_rows():
    """Verify estimate costs for probabilities sums component rows."""
    df = pd.DataFrame(
        [
            {COL_CPS: 340, COL_COST_COMPONENT: "seed", COL_UNIT: "usd/ha", "value": 50.0},
            {COL_CPS: 340, COL_COST_COMPONENT: "planting", COL_UNIT: "usd/ha", "value": 50.0},
            {COL_CPS: 590, COL_COST_COMPONENT: "planning", COL_UNIT: "usd/ha", "value": 150.0},
        ]
    )
    model = DummyModel(df, avg_area_ha=1.0)

    probs = _estimate_costs_for_probabilities(model)
    prob_by_cps = {
        int(row[COL_CPS]): float(row[COL_PROBABILITY])
        for _, row in probs.iterrows()
    }

    # CPS 340 representative total is 100/ha, not just the first 50/ha row.
    assert math.isclose(prob_by_cps[340], 0.6, rel_tol=0.0, abs_tol=1e-12)
    assert math.isclose(prob_by_cps[590], 0.4, rel_tol=0.0, abs_tol=1e-12)


def test_cost_unit_alias_usd_per_ha_behaves_like_canonical_usd_per_ha():
    """Verify cost unit alias USD per ha behaves like canonical USD per ha."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 340,
                COL_UNIT: "usd per ha",
                "value": 100.0,
            }
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=340, quantity=2.0)

    assert math.isclose(total, 200.0, rel_tol=0.0, abs_tol=1e-9)


def test_cost_unit_alias_usd_per_project_behaves_like_canonical_usd_per_project():
    """Verify cost unit alias USD per project behaves like canonical USD per project."""
    df = pd.DataFrame(
        [
            {
                COL_CPS: 590,
                COL_UNIT: "usd per project",
                "value": 750.0,
            }
        ]
    )
    model = DummyModel(df)

    total = _get_bmp_cost(model, cps=590, quantity=2.0)

    assert math.isclose(total, 750.0, rel_tol=0.0, abs_tol=1e-9)