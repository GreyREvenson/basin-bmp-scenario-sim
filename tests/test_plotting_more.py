"""Regression tests for plotting more."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.common.columns import COL_MEAN, COL_OID, COL_POLLUTANT, COL_TARGET
from basin_bmp_sim.config.keys import CFG_BMP_COST
from basin_bmp_sim.domain.annual_input_keys import (
    DATA_OUTLET_LOC,
    DATA_OUTLET_MEAN,
    DATA_OUTLET_TARGET,
    DATA_POLLUTANTS,
)
from basin_bmp_sim.outputs.annual_trajectories import (
    XAXIS_COST,
    YAXIS_MEAN,
    YAXIS_TARGET,
    YAXIS_TOTAL,
)
from basin_bmp_sim.analysis.reporting.annual_trajectory_figures import _build_line_segments, make_summary_plots


class DummyLogger:
    """Test double implementing Dummy Logger."""
    def __init__(self) -> None:
        """Initialize the test double and its stored inputs."""
        self.messages: list[tuple[str, str]] = []

    def log(self, *args, **kwargs):
        """Accept a log message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None

    def verbose(self, message, *args, **kwargs):
        """Accept a verbose-level message in the test logger.

        Parameters
        ----------
        message : str
            Diagnostic message or expected error text for the test case.
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        self.messages.append(("verbose", str(message)))

    def info(self, message, *args, **kwargs):
        """Accept a info-level message in the test logger.

        Parameters
        ----------
        message : str
            Diagnostic message or expected error text for the test case.
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        self.messages.append(("info", str(message)))

    def warning(self, message, *args, **kwargs):
        """Accept a warning-level message in the test logger.

        Parameters
        ----------
        message : str
            Diagnostic message or expected error text for the test case.
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        self.messages.append(("warning", str(message)))


def test_build_line_segments_starts_each_scenario_at_origin() -> None:
    """Verify build line segments starts each scenario at origin."""
    by_scenario = {
        1: [(10.0, 1.0), (12.0, 2.0)],
        2: [(5.0, 0.5)],
    }

    lines = _build_line_segments(
        by_scenario,
        pollutant="TN",
        oid="1",
        x_axis="cost",
        y_axis="total",
    )

    assert lines[0] == [(0.0, 0.0), (10.0, 1.0)]
    assert lines[2] == [(0.0, 0.0), (5.0, 0.5)]


def test_build_line_segments_returns_empty_list_for_empty_scenarios() -> None:
    """Verify build line segments returns empty list for empty scenarios."""
    lines = _build_line_segments(
        {},
        pollutant="TN",
        oid="1",
        x_axis="cost",
        y_axis="total",
    )

    assert lines == []


def test_make_summary_plots_warns_once_for_missing_target_denominator(tmp_path) -> None:
    """Verify make summary plots warns once for missing target denominator.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    logger = DummyLogger()
    cfg = {
        CFG_BMP_COST: "bmp_cost.csv",
    }
    data = {
        DATA_POLLUTANTS: ["TN"],
        DATA_OUTLET_LOC: pd.DataFrame({COL_OID: [1]}),
        DATA_OUTLET_TARGET: pd.DataFrame(
            [{COL_OID: "1", COL_POLLUTANT: "TN", COL_TARGET: 0.0}]
        ),
    }
    scenario_records = {
        ("TN", "1", XAXIS_COST, YAXIS_TOTAL): [(1, 100.0, 5.0), (1, 200.0, 4.0)],
        ("TN", "1", XAXIS_COST, YAXIS_TARGET): [(1, 100.0, 0.5), (1, 200.0, 0.4)],
    }

    make_summary_plots(cfg, data, scenario_records, tmp_path, logger)

    warnings = [msg for level, msg in logger.messages if level == "warning"]
    target_warnings = [msg for msg in warnings if "missing or nonpositive outlet target denominator" in msg]
    assert len(target_warnings) == 1


def test_make_summary_plots_warns_once_for_missing_mean_denominator(tmp_path) -> None:
    """Verify make summary plots warns once for missing mean denominator.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    logger = DummyLogger()
    cfg = {
        CFG_BMP_COST: "bmp_cost.csv",
    }
    data = {
        DATA_POLLUTANTS: ["TN"],
        DATA_OUTLET_LOC: pd.DataFrame({COL_OID: [1]}),
        DATA_OUTLET_MEAN: pd.DataFrame(
            [{COL_OID: "1", COL_POLLUTANT: "TN", COL_MEAN: np.nan}]
        ),
    }
    scenario_records = {
        ("TN", "1", XAXIS_COST, YAXIS_TOTAL): [(1, 100.0, 5.0), (1, 200.0, 4.0)],
        ("TN", "1", XAXIS_COST, YAXIS_MEAN): [(1, 100.0, 0.5), (1, 200.0, 0.4)],
    }

    make_summary_plots(cfg, data, scenario_records, tmp_path, logger)

    warnings = [msg for level, msg in logger.messages if level == "warning"]
    mean_warnings = [msg for msg in warnings if "missing or nonpositive outlet mean denominator" in msg]
    assert len(mean_warnings) == 1


def test_make_summary_plots_skips_empty_axis_combination_without_warning_when_no_records(tmp_path) -> None:
    """Verify make summary plots skips empty axis combination without warning when no records.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    logger = DummyLogger()
    cfg = {CFG_BMP_COST: "bmp_cost.csv"}
    data = {
        DATA_POLLUTANTS: ["TN"],
        DATA_OUTLET_LOC: pd.DataFrame({COL_OID: [1]}),
    }
    scenario_records = {
        ("TN", "1", XAXIS_COST, YAXIS_TOTAL): [(1, 100.0, 5.0)],
    }

    make_summary_plots(cfg, data, scenario_records, tmp_path, logger)

    warnings = [msg for level, msg in logger.messages if level == "warning"]
    assert not any("no trajectory segments" in msg for msg in warnings)