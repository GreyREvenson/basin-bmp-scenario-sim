"""Synthetic full-model smoke tests.

Despite the historical filename, these tests intentionally do not exercise the
CLI or any shipped example YAML.  CLI/config-path behavior is covered by the
run_model and config-path unit tests; these tests exercise model execution from
normalized in-memory inputs.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
import pytest

from model_test_cases import make_plet_rusle_case, make_statistical_case
from basin_bmp_sim.execution.annual.runner import AnnualEnsembleRunner


def _capture_model_writes(monkeypatch):
    """Capture model writes for this regression.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.

    Returns
    -------
    dict[Path, pd.DataFrame]
        Constructed or selected ``written`` fixture value.
    """
    written: dict[Path, pd.DataFrame] = {}

    def capture(df: pd.DataFrame, path: Path, *, logger) -> None:
        """Record produced scientific values for subsequent assertions.

        Parameters
        ----------
        df : pandas.DataFrame
            Tabular fixture supplied to the transformation or validator.
        path : pathlib.Path
            Filesystem location read or written by the helper.
        logger : object
            Logger or logger double used to record diagnostic messages.
        """
        del logger
        written[Path(path).relative_to(Path(path).parents[1])] = df.copy()

    monkeypatch.setattr("basin_bmp_sim.common.io._write_parquet_atomic", capture)
    return written


def test_failed_scenario_table_keeps_native_run_incomplete(tmp_path, monkeypatch):
    """Verify failed scenario table keeps native run incomplete.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    output = tmp_path / "outputs"
    cfg, data = make_statistical_case(
        output, n_jobs=1, n_scenarios=1, random_seed=31001, bmp_limit_n=2,
    )
    def fail_table(df, path, *, logger):
        """Inject the failure required by the surrounding regression case.

        Parameters
        ----------
        df : pandas.DataFrame
            Tabular fixture supplied to the transformation or validator.
        path : pathlib.Path
            Filesystem location read or written by the helper.
        logger : object
            Logger or logger double used to record diagnostic messages.
        """
        raise OSError("scenario table unavailable")

    monkeypatch.setattr("basin_bmp_sim.common.io._write_parquet_atomic", fail_table)
    runner = AnnualEnsembleRunner(cfg, data, logging.getLogger(__name__))
    with pytest.raises(OSError, match="scenario table unavailable"):
        runner.run_all_scenarios()
    assert (output / "scenario_definitions" / "s1.json").is_file()
    assert json.loads((output / "run_manifest.json").read_bytes()) == {
        "schema_version": 1, "status": "incomplete", "requested_scenarios": 1,
    }
    with pytest.raises(ValueError, match="not empty"):
        runner.run_all_scenarios()


def test_synthetic_statistical_case_runs_end_to_end(tmp_path, monkeypatch) -> None:
    """Verify synthetic statistical case runs end to end.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    written = _capture_model_writes(monkeypatch)
    cfg, data = make_statistical_case(
        tmp_path / "outputs",
        n_jobs=1,
        n_scenarios=1,
        random_seed=31001,
        bmp_limit_n=2,
    )

    records = AnnualEnsembleRunner(cfg, data, logging.getLogger("smoke.statistical")).run_all_scenarios()

    assert records
    assert Path("bmps", "s1.parquet") in written
    assert Path("parcels", "s1.parquet") in written
    assert Path("scenario_metrics", "s1.parquet") in written


def test_synthetic_plet_case_uses_supplied_hydrology_and_subsurface_efficiency(
    tmp_path, monkeypatch
) -> None:
    """Verify synthetic PLET case uses supplied hydrology and subsurface efficiency.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    written = _capture_model_writes(monkeypatch)
    cfg, data = make_plet_rusle_case(
        tmp_path / "outputs",
        n_jobs=1,
        n_scenarios=1,
        random_seed=31002,
        bmp_limit_n=1,
    )

    # Force a single known CPS so pathway-efficiency expectations are deterministic.
    data["cps"] = [340]
    data["bmp_eff"] = data["bmp_eff"][data["bmp_eff"]["cps"] == 340].reset_index(drop=True)

    AnnualEnsembleRunner(cfg, data, logging.getLogger("smoke.plet")).run_all_scenarios()

    parameter_frames = [
        df for key, df in written.items() if key == Path("load_parameters", "s1.parquet")
    ]
    assert len(parameter_frames) == 1
    params = parameter_frames[0]

    # The synthetic case deliberately uses non-reference values.  Their presence
    # demonstrates that model behavior follows supplied hydrology input rather
    # than a source-level fallback table.
    assert params["initial_cn"].astype(float).to_numpy() == pytest.approx([73.0, 73.0, 73.0])
    assert params["initial_infiltration_fraction"].astype(float).to_numpy() == pytest.approx(
        [0.37, 0.37, 0.37]
    )

    # CPS 340 has TN subsurface efficiency fixed at zero, while TP is 0.10.
    # Therefore TN subsurface load is unchanged for every parcel; TP changes only
    # on the parcel receiving the BMP.
    assert (params["initial_subsurface_tn_load_rate_kg_ha_yr"] == params[
        "final_subsurface_tn_load_rate_kg_ha_yr"
    ]).all()
    assert (
        params["final_subsurface_tp_load_rate_kg_ha_yr"]
        <= params["initial_subsurface_tp_load_rate_kg_ha_yr"]
    ).all()
