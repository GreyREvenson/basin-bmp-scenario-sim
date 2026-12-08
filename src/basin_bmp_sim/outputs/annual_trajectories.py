"""Read, validate and persist canonical annual outlet trajectories.

This module owns the normalized trajectory table and its conversion to/from
annual result records. Low-level Parquet reads and atomic publication remain
in common.io. Importing these output contracts does not load figure renderers.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple, Union

import numpy as np
import pandas as pd

from basin_bmp_sim.common import io

DIR_OUTLET_TRAJECTORIES = "outlet_trajectories"
FILE_ALL_SCENARIOS_PARQUET = "all_scenarios.parquet"

# Axis IDs serialized in each annual trajectory row.
XAXIS_COST = "cost"
XAXIS_COUNT = "count"
YAXIS_TOTAL = "total"
YAXIS_TARGET = "target"
YAXIS_MEAN = "mean"


def _flatten_plot_records(
    merged: Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]
) -> pd.DataFrame:
    """Convert plot records into the normalized serialized trajectory table.

        Parameters
        ----------
        merged : Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]
            Merged trajectory records keyed by pollutant, outlet, and axis definitions.

        Returns
        -------
        pd.DataFrame
            Normalized trajectory table suitable for serialization.

    """
    rows: List[Dict[str, Any]] = []
    step_counters: Dict[Tuple[int, str, str, str, str], int] = defaultdict(int)
    for (pol, oid, xax, yax), points in merged.items():
        for sid, xval, yval in points:
            counter_key = (int(sid), str(pol), str(oid), str(xax), str(yax))
            step_counters[counter_key] += 1
            rows.append(
                {
                    "scenario": int(sid),
                    "pollutant": str(pol),
                    "oid": str(oid),
                    "x_axis": str(xax),
                    "y_axis": str(yax),
                    "step": int(step_counters[counter_key]),
                    "x_value": float(xval),
                    "y_value": float(yval),
                }
            )
    columns = [
        "scenario", "pollutant", "oid", "x_axis", "y_axis",
        "step", "x_value", "y_value",
    ]
    if not rows:
        return pd.DataFrame(columns=columns)
    df = pd.DataFrame(rows)
    return df.sort_values(
        ["scenario", "pollutant", "oid", "x_axis", "y_axis", "step"]
    ).reset_index(drop=True)


def validate_trajectory_table(df: pd.DataFrame) -> None:
    """Validate the canonical outlet-trajectory table schema and required values.

        Parameters
        ----------
        df : pd.DataFrame
            Input table to process.

        Raises
        ------
        ValueError
            If required trajectory columns are missing, blank, or contain non-finite numeric values.

    """
    required = {
        "scenario", "pollutant", "oid", "x_axis", "y_axis", "step", "x_value", "y_value"
    }
    if not required.issubset(df.columns):
        missing = sorted(required - set(df.columns))
        raise ValueError(f"Canonical trajectory table is missing required columns: {missing}")
    for column in ("scenario", "step", "x_value", "y_value"):
        numeric = pd.to_numeric(df[column], errors="coerce")
        invalid = ~np.isfinite(numeric)
        if invalid.any():
            bad_rows = df.loc[invalid].head(5).to_dict(orient="records")
            raise ValueError(
                f"Canonical trajectory table column {column!r} contains non-finite values; "
                f"example bad rows: {bad_rows}"
            )
    for column in ("pollutant", "oid", "x_axis", "y_axis"):
        blank = df[column].isna() | df[column].astype(str).str.strip().eq("")
        if blank.any():
            raise ValueError(
                f"Canonical trajectory table contains blank values in required column {column!r}"
            )


def load_trajectory_records(
    path: Union[str, Path],
) -> Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]:
    """Read and normalize canonical outlet-trajectory records for plotting.

    Parameters
    ----------
    path : Union[str, Path]
        Path to the canonical trajectory Parquet file.

    Returns
    -------
    Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]
        Trajectory records keyed by pollutant, outlet, x-axis, and y-axis definitions.
    """
    df = io.read_parquet_table(path)
    validate_trajectory_table(df)

    for column in ("scenario", "step", "x_value", "y_value"):
        df[column] = pd.to_numeric(df[column], errors="raise")

    out: Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]] = defaultdict(list)
    df = df.sort_values(["scenario", "pollutant", "oid", "x_axis", "y_axis", "step"])
    for _, row in df.iterrows():
        key = (str(row["pollutant"]), str(row["oid"]), str(row["x_axis"]), str(row["y_axis"]))
        out[key].append((int(row["scenario"]), float(row["x_value"]), float(row["y_value"])))
    return out


def collect_and_write_trajectories(
    results: list[dict], outputs_dir: Path, logger: Any,
    *, write_parquet: Callable | None = None,
) -> Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]:
    """Merge worker results in scenario order and persist the canonical table.

    Callers may supply a Parquet writer to capture the canonical table.

    Parameters
    ----------
    logger : logging.Logger
        Logger receiving diagnostic and progress messages.
    results : list of dict
        Worker trajectory mappings in scenario order; each key identifies
        pollutant, outlet and selected axes.
    outputs_dir : pathlib.Path
        Native run directory receiving the canonical outlet trajectory Parquet
        file.
    write_parquet : callable or None, optional
        Writer accepting a dataframe, destination path and logger; None uses the
        atomic Parquet writer.

    Returns
    -------
    dict
        Merged trajectory rows keyed by pollutant, outlet, x-axis and y-axis.
        Each row is (scenario ID, x value, y value).
    """
    merged = defaultdict(list)
    for recs in results:
        for key, values in recs.items():
            merged[key].extend(values)
    trajectory_path = Path(outputs_dir) / DIR_OUTLET_TRAJECTORIES / FILE_ALL_SCENARIOS_PARQUET
    if write_parquet is None:
        write_parquet = io._write_parquet_atomic
    write_parquet(_flatten_plot_records(merged), trajectory_path, logger=logger)
    logger.info(f"Wrote canonical outlet trajectories parquet: {trajectory_path}")
    return merged
