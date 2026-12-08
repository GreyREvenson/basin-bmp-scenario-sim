"""Reporting ownership preserves canonical results and lightweight imports."""
import logging
import json
import os
from pathlib import Path
import subprocess
import sys

import pandas as pd
import pytest

from basin_bmp_sim.common.io import _write_parquet_atomic
from basin_bmp_sim.outputs.annual_trajectories import (
    collect_and_write_trajectories, load_trajectory_records,
)


@pytest.mark.parametrize("subtree", ["science", "config", "outputs"])
def test_inventory_plot_output_protects_entire_package_after_renderer_move(tmp_path, monkeypatch, subtree):
    """Verify inventory plot output protects entire package after renderer move.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    subtree : str
        Subtree selected by the parameterized test.
    """
    from basin_bmp_sim.analysis.reporting import inventory_figures

    package = tmp_path / "basin_bmp_sim"
    renderer = package / "analysis/reporting/inventory_figures.py"
    renderer.parent.mkdir(parents=True)
    renderer.write_text("# simulated package location\n", encoding="utf-8")
    monkeypatch.setattr(inventory_figures, "__file__", str(renderer))
    source = tmp_path / "report.json"
    source.write_text(json.dumps({
        "kind": "bmp_inventory_decision_report", "schema_version": 1, "strategies": [],
    }), encoding="utf-8")
    output = package / subtree / "figures"
    with pytest.raises(ValueError, match="must not overwrite or overlap"):
        inventory_figures.plot_report(source, output)
    assert not output.parent.exists()


def test_reporting_packages_and_result_io_do_not_load_renderers_or_execution(tmp_path):
    """Verify reporting packages and result I/O do not load renderers or execution.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"))
    code = """
import sys
import basin_bmp_sim.analysis.reporting
import basin_bmp_sim.analysis.annual.bmp_summaries
import basin_bmp_sim.outputs.annual_trajectories
unexpected = sorted(name for name in sys.modules if name.startswith((
    'matplotlib', 'basin_bmp_sim.execution', 'basin_bmp_sim.science',
    'basin_bmp_sim.interfaces.bmi',
)))
assert not unexpected, unexpected
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, env=env,
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_annual_trajectory_round_trip_preserves_schema_series_and_step_order(tmp_path):
    """Verify annual trajectory round trip preserves schema series and step order.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    pytest.importorskip("pyarrow")
    tn = ("TN", "outlet", "bmp_count", "load_kg_per_year")
    tp = ("TP", "outlet", "bmp_count", "load_kg_per_year")
    results = [
        {tn: [(2, 0., 12.), (2, 1., 9.)], tp: [(2, 0., 3.)]},
        {tn: [(1, 0., 10.), (1, 1., 6.)], tp: [(1, 0., 2.5)]},
    ]
    merged = collect_and_write_trajectories(
        results, tmp_path, logging.getLogger(__name__), write_parquet=_write_parquet_atomic,
    )
    path = tmp_path / "outlet_trajectories/all_scenarios.parquet"
    assert path.is_file()
    assert merged[tn] == results[0][tn] + results[1][tn]
    frame = pd.read_parquet(path)
    assert list(frame.columns) == [
        "scenario", "pollutant", "oid", "x_axis", "y_axis", "step", "x_value", "y_value",
    ]
    assert frame[["scenario", "pollutant", "step"]].values.tolist() == [
        [1, "TN", 1], [1, "TN", 2], [1, "TP", 1],
        [2, "TN", 1], [2, "TN", 2], [2, "TP", 1],
    ]
    assert load_trajectory_records(path) == {
        tn: [(1, 0., 10.), (1, 1., 6.), (2, 0., 12.), (2, 1., 9.)],
        tp: [(1, 0., 2.5), (2, 0., 3.)],
    }
    assert not path.with_name(path.name + ".tmp").exists()


@pytest.mark.parametrize("column,value,match", [
    ("x_value", float("nan"), "non-finite"),
    ("oid", " ", "blank"),
])
def test_annual_output_reader_rejects_invalid_stored_values(tmp_path, column, value, match):
    """Verify annual output reader rejects invalid stored values.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    column : str
        Column selected for the input transformation or validation.
    value : float or str
        Candidate value supplied to the behavior under test.
    match : str
        Pattern expected in the reported error or diagnostic text.
    """
    pytest.importorskip("pyarrow")
    row = {"scenario": 1, "pollutant": "TN", "oid": "outlet",
           "x_axis": "bmp_count", "y_axis": "load_kg_per_year",
           "step": 1, "x_value": 0., "y_value": 10.}
    row[column] = value
    path = tmp_path / "invalid.parquet"
    pd.DataFrame([row]).to_parquet(path, index=False)
    with pytest.raises(ValueError, match=match):
        load_trajectory_records(path)
