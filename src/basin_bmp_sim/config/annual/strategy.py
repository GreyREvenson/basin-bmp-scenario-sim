"""Load parcel and practice selection weights and costs for native annual runs."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd

from basin_bmp_sim.common.columns import COL_CPS, COL_PID, COL_PROBABILITY
from basin_bmp_sim.common.io import read_csv_table
from basin_bmp_sim.common.parameter_bounds import NONNEGATIVE_DOMAIN
from basin_bmp_sim.common.table_normalization import normalize_columns
from basin_bmp_sim.config.keys import CFG_BMP_COST, ci_get
from basin_bmp_sim.bmp_generation.cost_tables import load_cost_table


def validate_bmp_selection_table(df: pd.DataFrame, cps: Sequence[int]) -> None:
    """Validate a normalized explicit BMP-selection weight table.

        Parameters
        ----------
        df : pd.DataFrame
            Input table to process.
        cps : Sequence[int]
            Conservation Practice Standard (CPS) code or codes.

        Raises
        ------
        ValueError
            If CPS identifiers or selection weights are invalid, duplicated, missing, or do not define positive total weight.

    """
    required = {COL_CPS, COL_PROBABILITY}
    if not required.issubset(df.columns):
        raise ValueError(
            f"bmp selection file must contain {sorted(required)} or an accepted selection-weight alias"
        )
    cps_numeric = pd.to_numeric(df[COL_CPS], errors="coerce")
    invalid_cps = (~np.isfinite(cps_numeric)) | (cps_numeric % 1 != 0)
    if invalid_cps.any():
        bad_rows = df.loc[invalid_cps, [COL_CPS, COL_PROBABILITY]].head(5).to_dict(orient="records")
        raise ValueError(
            "bmp selection cps values must be finite integers; "
            f"example bad rows: {bad_rows}"
        )
    configured_cps = {int(value) for value in cps}
    filtered_cps = cps_numeric.astype(int)
    duplicated = filtered_cps.duplicated(keep=False)
    if duplicated.any():
        duplicate_cps = sorted(filtered_cps.loc[duplicated].unique().tolist())
        raise ValueError(
            "bmp selection file contains duplicate selection-weight rows for cps values: "
            f"{duplicate_cps}"
        )
    probs = pd.to_numeric(df[COL_PROBABILITY], errors="coerce")
    invalid = (~np.isfinite(probs)) | (probs < 0.0)
    if invalid.any():
        bad_rows = df.loc[invalid, [COL_CPS, COL_PROBABILITY]].head(5).to_dict(orient="records")
        raise ValueError(
            "bmp selection weights must be finite and nonnegative; "
            f"example bad rows: {bad_rows}"
        )
    found_cps = set(filtered_cps.tolist())
    missing = sorted(configured_cps - found_cps)
    if missing:
        raise ValueError(f"bmp selection file is missing probability rows for cps values: {missing}")
    if float(probs.sum()) <= 0.0:
        raise ValueError("bmp_sel selection weights sum to zero or negative")


def load_bmp_selection_probabilities(
    path: Union[str, Path],
    cps: Sequence[int],
    logger: Any,
) -> pd.DataFrame:
    """Read and normalize explicit BMP-selection probabilities.

    Parameters
    ----------
    path : Union[str, Path]
        Path to the BMP-selection probability CSV file.
    cps : Sequence[int]
        Conservation Practice Standard (CPS) code or codes.
    logger : Any
        Logger used for diagnostic and progress messages.

    Returns
    -------
    pd.DataFrame
        Normalized BMP-selection probability table.
    """
    logger.verbose(f"Reading BMP selection probabilities from {path}")
    df = normalize_columns(read_csv_table(path))

    if COL_PROBABILITY not in df.columns:
        alias = next((name for name in ("pr", "p") if name in df.columns), None)
        if alias is not None:
            df[COL_PROBABILITY] = df[alias]

    if COL_CPS in df.columns:
        cps_numeric = pd.to_numeric(df[COL_CPS], errors="coerce")
        finite_integer = np.isfinite(cps_numeric) & (cps_numeric % 1 == 0)
        df.loc[finite_integer, COL_CPS] = cps_numeric.loc[finite_integer].astype(int)

    if COL_PROBABILITY in df.columns:
        df[COL_PROBABILITY] = pd.to_numeric(df[COL_PROBABILITY], errors="coerce")

    configured_cps = {int(value) for value in cps}
    if COL_CPS in df.columns:
        df = df[df[COL_CPS].isin(configured_cps)].copy()

    validate_bmp_selection_table(df, cps)
    df[COL_CPS] = df[COL_CPS].astype(int)
    df[COL_PROBABILITY] = df[COL_PROBABILITY].astype(float)
    df[COL_PROBABILITY] = df[COL_PROBABILITY] / float(df[COL_PROBABILITY].sum())

    result = df[[COL_CPS, COL_PROBABILITY]].reset_index(drop=True)
    logger.verbose(
        f"Loaded explicit BMP selection probabilities from {path}: "
        f"{result.to_dict(orient='records')}"
    )
    return result


def _load_bmp_cost(cfg: Dict[str, Any], cps: List[int], logger: Any) -> Optional[pd.DataFrame]:
    """Optionally load BMP cost inputs.

    Parameters
    ----------
    cfg : dict[str, Any]
        Configuration mapping.
    cps : list[int]
        BMP CPS codes to retain.
    logger : Any
        Logger used for progress and warning messages.

    Returns
    -------
    pandas.DataFrame or None
        BMP cost table filtered to the requested BMPs, or ``None`` when no
        usable cost table is configured.
    """
    path = ci_get(cfg, CFG_BMP_COST)
    if path is None:
        return None
    return load_cost_table(path, cps, logger)


def _load_parcel_selection(
    cfg: Dict[str, Any], parcels: pd.DataFrame, logger: Any,
    *, input_tables: Optional[Mapping[str, pd.DataFrame]] = None,
) -> pd.DataFrame:
    """Load optional parcel selection weights from ``input_selection_weight``.

    A row with ``pid IS NULL`` supplies the default weight; exact integer PID
    rows override it.

    Parameters
    ----------
    cfg : mapping
        Native annual model configuration with resolved input paths and the
        scientific settings required by this loader or evaluator.
    parcels : pd.DataFrame
        Parcel rows with identifiers and physical dimensions; spatial
        operations also require geometry and CRS.
    logger : logging.Logger
        Logger receiving validation, preparation, or realization diagnostics;
        framework loggers also support the verbose level.
    input_tables : Optional[Mapping[str, pd.DataFrame]]
        Already resolved input tables keyed by logical table name; absent
        tables may be read from configured sources.

    Returns
    -------
    pandas.DataFrame
        Eligible parcel IDs with normalized selection probabilities derived
        from the optional input weight table or equal weighting.
    """
    from basin_bmp_sim.config.annual.geopackage_schema import GPKG_INPUT_SELECTION_WEIGHT
    from basin_bmp_sim.config.annual.tables import _load_fixed_numeric_variable_table

    if parcels.empty:
        raise ValueError("No parcels available for selection")
    table = _load_fixed_numeric_variable_table(
        cfg, GPKG_INPUT_SELECTION_WEIGHT, [COL_PID], logger,
        required=False, domain=NONNEGATIVE_DOMAIN,
        input_tables=input_tables,
    )
    parcel_ids = [int(pid) for pid in parcels[COL_PID].tolist()]
    if table is None or table.empty:
        return pd.DataFrame({
            COL_PID: parcel_ids,
            COL_PROBABILITY: np.full(len(parcels), 1.0 / len(parcels)),
        })
    table = table.copy()
    default_rows = table[table[COL_PID].isna()]
    if len(default_rows) > 1:
        raise ValueError(
            f"{GPKG_INPUT_SELECTION_WEIGHT} may contain at most one NULL-pid default row"
        )
    default_value = None if default_rows.empty else float(default_rows.iloc[0]["value"])
    exact = {
        int(row[COL_PID]): float(row["value"])
        for _, row in table[table[COL_PID].notna()].iterrows()
    }
    unknown = sorted(set(exact) - set(parcel_ids))
    if unknown:
        raise ValueError(
            f"{GPKG_INPUT_SELECTION_WEIGHT} references parcel IDs not found after clipping: {unknown[:10]}"
        )
    weights = []
    for pid in parcel_ids:
        if pid in exact:
            weights.append(exact[pid])
        elif default_value is not None:
            weights.append(default_value)
        else:
            raise ValueError(
                f"{GPKG_INPUT_SELECTION_WEIGHT} has no value for pid={pid}; "
                "supply the parcel explicitly or add one row with pid=NULL"
            )
    weights_arr = np.asarray(weights, dtype=float)
    if ((~np.isfinite(weights_arr)) | (weights_arr < 0.0)).any():
        raise ValueError(
            f"{GPKG_INPUT_SELECTION_WEIGHT} values must be finite and >= 0"
        )
    total = float(weights_arr.sum())
    if total <= 0.0:
        raise ValueError(f"{GPKG_INPUT_SELECTION_WEIGHT} values sum to zero or negative")
    return pd.DataFrame({
        COL_PID: parcel_ids,
        COL_PROBABILITY: weights_arr / total,
    })
