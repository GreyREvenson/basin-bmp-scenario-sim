"""Regression tests for reproducibility helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Dict

import pandas as pd


def canonical_output_paths(outputs_dir: Path, *, expect_load_parameters: bool) -> Dict[str, Path]:
    """List the canonical native output paths under a run directory.

    Parameters
    ----------
    outputs_dir : pathlib.Path
        Directory receiving the model output tables.
    expect_load_parameters : bool
        Whether native ``load_parameters`` output Parquet files are required.

    Returns
    -------
    Dict[str, Path]
        Constructed or selected ``paths`` fixture value.
    """
    paths = {
        "bmps_s1": outputs_dir / "bmps" / "s1.parquet",
        "parcels_s1": outputs_dir / "parcels" / "s1.parquet",
        "scenario_metrics_s1": outputs_dir / "scenario_metrics" / "s1.parquet",
        "outlet_trajectories_all": outputs_dir / "outlet_trajectories" / "all_scenarios.parquet",
    }
    if expect_load_parameters:
        paths["load_parameters_s1"] = outputs_dir / "load_parameters" / "s1.parquet"
    return paths


def assert_canonical_outputs_exist(outputs_dir: Path, *, expect_load_parameters: bool) -> None:
    """Assert that the expected native output files were published.

    Parameters
    ----------
    outputs_dir : pathlib.Path
        Directory receiving the model output tables.
    expect_load_parameters : bool
        Whether native ``load_parameters`` output Parquet files are required.
    """
    for name, path in canonical_output_paths(
        outputs_dir, expect_load_parameters=expect_load_parameters
    ).items():
        assert path.exists(), f"Missing canonical output {name}: {path}"


def read_canonical_outputs(
    outputs_dir: Path, *, expect_load_parameters: bool
) -> Dict[str, pd.DataFrame]:
    """Read the native output tables used for regression comparisons.

    Parameters
    ----------
    outputs_dir : pathlib.Path
        Directory receiving the model output tables.
    expect_load_parameters : bool
        Whether native ``load_parameters`` output Parquet files are required.

    Returns
    -------
    Dict[str, pd.DataFrame]
        Response supplied by the fixture for this regression.
    """
    assert_canonical_outputs_exist(outputs_dir, expect_load_parameters=expect_load_parameters)
    return {
        name: pd.read_parquet(path)
        for name, path in canonical_output_paths(
            outputs_dir, expect_load_parameters=expect_load_parameters
        ).items()
    }


def _stable_sort_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Sort table columns into a deterministic comparison order.

    Parameters
    ----------
    df : pandas.DataFrame
        Tabular fixture supplied to the transformation or validator.

    Returns
    -------
    pandas.DataFrame
        Result of the fixture call to ``df.reindex``.
    """
    return df.reindex(sorted(df.columns), axis=1)


def _stable_sort_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Sort table rows into a deterministic comparison order.

    Parameters
    ----------
    df : pandas.DataFrame
        Tabular fixture supplied to the transformation or validator.

    Returns
    -------
    pandas.DataFrame
        Result of the fixture call to ``df.reset_index``.
    """
    if df.empty:
        return df.reset_index(drop=True)

    preferred = ["scenario", "pid", "cps", "pollutant", "outlet", "x_axis", "y_axis", "x", "y"]
    present_preferred = [c for c in preferred if c in df.columns]
    remaining = [c for c in df.columns if c not in present_preferred]
    sort_cols = present_preferred + remaining

    return df.sort_values(by=sort_cols, kind="mergesort").reset_index(drop=True)


def normalize_df(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize an output table for a stable regression comparison.

    Parameters
    ----------
    df : pandas.DataFrame
        Tabular fixture supplied to the transformation or validator.

    Returns
    -------
    pandas.DataFrame
        Constructed or selected ``out`` fixture value.
    """
    out = df.copy()

    for col in out.columns:
        if pd.api.types.is_object_dtype(out[col]) or pd.api.types.is_string_dtype(out[col]):
            out[col] = out[col].astype(str)

    out = _stable_sort_columns(out)
    out = _stable_sort_rows(out)
    return out


def assert_outputs_equal(
    outputs_a: Dict[str, pd.DataFrame],
    outputs_b: Dict[str, pd.DataFrame],
    *,
    atol: float = 1e-12,
    rtol: float = 0.0,
) -> None:
    """Assert equality of normalized native output tables.

    Parameters
    ----------
    outputs_a : Dict[str, pd.DataFrame]
        Outputs a supplied by the fixture or patched caller.
    outputs_b : Dict[str, pd.DataFrame]
        Outputs b supplied by the fixture or patched caller.
    atol : float, optional
        Atol supplied by the fixture or patched caller. Defaults to ``1e-12``.
    rtol : float, optional
        Rtol supplied by the fixture or patched caller. Defaults to ``0.0``.
    """
    assert set(outputs_a) == set(outputs_b), "Canonical output sets differ between runs"

    for name in sorted(outputs_a):
        left = normalize_df(outputs_a[name])
        right = normalize_df(outputs_b[name])
        pd.testing.assert_frame_equal(
            left,
            right,
            check_dtype=False,
            check_like=False,
            atol=atol,
            rtol=rtol,
        )


def _expected_scenarios_for_output(name: str, n_scenarios: int) -> set[int]:
    """Determine the realization IDs expected in an output table.

    Parameters
    ----------
    name : str
        Name used to identify the fixture, table or output in this test.
    n_scenarios : int
        Number of native annual realizations requested.

    Returns
    -------
    set[int]
        Response supplied by the fixture for this regression.
    """
    if name.endswith("_s1"):
        return {1}
    if name.endswith("_all"):
        return set(range(1, int(n_scenarios) + 1))
    return set(range(1, int(n_scenarios) + 1))


def assert_expected_scenarios_present(
    outputs: Dict[str, pd.DataFrame],
    *,
    n_scenarios: int,
) -> None:
    """Assert that each requested realization is represented in the outputs.

    Parameters
    ----------
    outputs : Dict[str, pd.DataFrame]
        Outputs supplied by the fixture or patched caller.
    n_scenarios : int
        Number of native annual realizations requested.
    """
    for name, df in outputs.items():
        if "scenario" not in df.columns:
            continue
        expected = _expected_scenarios_for_output(name, n_scenarios)
        got = set(pd.to_numeric(df["scenario"], errors="raise").astype(int).tolist())
        assert got == expected, f"{name} scenario ids differ: expected {expected}, got {got}"


def assert_cross_output_consistency(
    outputs: Dict[str, pd.DataFrame],
    *,
    expect_load_parameters: bool,
) -> None:
    """Check that related native output tables describe the same realizations.

    Parameters
    ----------
    outputs : Dict[str, pd.DataFrame]
        Outputs supplied by the fixture or patched caller.
    expect_load_parameters : bool
        Whether native ``load_parameters`` output Parquet files are required.
    """
    metrics = outputs["scenario_metrics_s1"] if "scenario_metrics_s1" in outputs else None
    traj = outputs["outlet_trajectories_all"]

    assert "scenario" in traj.columns, "outlet_trajectories must include scenario"

    if metrics is not None and "scenario" in metrics.columns:
        metrics_scenarios = set(pd.to_numeric(metrics["scenario"], errors="raise").astype(int))
        traj_scenarios = set(pd.to_numeric(traj["scenario"], errors="raise").astype(int))
        assert metrics_scenarios.issubset(traj_scenarios), (
            "scenario_metrics scenario ids must be represented in outlet_trajectories"
        )

    parcels = outputs["parcels_s1"]
    assert "scenario" in parcels.columns, "parcels must include scenario"

    if expect_load_parameters:
        lp = outputs["load_parameters_s1"]
        assert "scenario" in lp.columns, "load_parameters must include scenario"
        assert "pid" in parcels.columns and "pid" in lp.columns, (
            "parcels and load_parameters must include pid for consistency checks"
        )

        parcels_keys = set(
            zip(
                pd.to_numeric(parcels["scenario"], errors="raise").astype(int),
                parcels["pid"].astype(str),
            )
        )
        lp_keys = set(
            zip(
                pd.to_numeric(lp["scenario"], errors="raise").astype(int),
                lp["pid"].astype(str),
            )
        )
        assert parcels_keys == lp_keys, "parcels and load_parameters keys differ"