"""Validate numeric input columns and distribution rows against physical bounds."""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from basin_bmp_sim.common.distributions import stats_from_row
from basin_bmp_sim.common.parameter_bounds import (
    EFFICIENCY_DOMAIN,
    NONNEGATIVE_DOMAIN,
    ParameterBounds,
    validate_scalar_in_domain,
)
from basin_bmp_sim.common.utils import is_nonblank
from basin_bmp_sim.config.keys import (
    CFG_BMP_COST,
    CFG_BMP_EFFICIENCY,
    CFG_POLLUTANT_LOAD_RATE,
    LOAD_CONCENTRATIONS,
    LOAD_GROUNDWATER_CONCENTRATIONS,
)


_TABLE_PHYSICAL_DOMAINS: dict[str, ParameterBounds] = {
    CFG_POLLUTANT_LOAD_RATE: NONNEGATIVE_DOMAIN,
    CFG_BMP_EFFICIENCY: EFFICIENCY_DOMAIN,
    CFG_BMP_COST: NONNEGATIVE_DOMAIN,
    LOAD_CONCENTRATIONS: NONNEGATIVE_DOMAIN,
    LOAD_GROUNDWATER_CONCENTRATIONS: NONNEGATIVE_DOMAIN,
}


def validate_numeric_columns_in_domain(
    df: pd.DataFrame,
    columns: Sequence[str],
    domain: ParameterBounds,
    label: str,
) -> None:
    """Validate dataframe columns against one physical numeric domain.

    Parameters
    ----------
    df : pandas.DataFrame
        Input table containing the columns to validate.
    columns : sequence of str
        Numeric columns that share the physical domain.
    domain : ParameterBounds
        Allowed physical domain.
    label : str
        Dataset label used in validation errors.
    """
    if df is None or df.empty:
        return
    for column in columns:
        if column not in df.columns:
            continue
        numeric = pd.to_numeric(df[column], errors="coerce")
        invalid = ~np.isfinite(numeric.to_numpy(dtype=float))
        if domain.low is not None:
            invalid |= (numeric < domain.low).to_numpy() if domain.low_inclusive else (numeric <= domain.low).to_numpy()
        if domain.high is not None:
            invalid |= (numeric > domain.high).to_numpy() if domain.high_inclusive else (numeric >= domain.high).to_numpy()
        if np.any(invalid):
            bad_index = df.index[np.asarray(invalid, dtype=bool)][0]
            bad_value = df.loc[bad_index, column]
            raise ValueError(
                f"{label} row {bad_index} {column}={bad_value!r} is outside the "
                f"allowed physical domain {domain.describe()}"
            )


def validate_physical_distribution_rows(df: pd.DataFrame, label: str) -> None:
    """Validate supplied distribution statistics against physical input domains.

    Normal rows are allowed for bounded quantities because the sampler treats
    the physical domain as explicit truncation support. The supplied mean and
    any explicit endpoints/percentiles must nevertheless be physically valid.
    Standard deviation is a spread parameter and is checked separately by
    :func:`validate_numeric_distribution_rows`.
    """
    if df is None or df.empty:
        return
    table_domain = _TABLE_PHYSICAL_DOMAINS.get(str(label).strip().lower())
    for index, row in df.iterrows():
        domain = table_domain
        parameter = None
        if "parameter" in row.index and is_nonblank(row.get("parameter")):
            from basin_bmp_sim.science.annual.parameters import physical_parameter_domain

            parameter = str(row.get("parameter")).strip().lower()
            domain = physical_parameter_domain(parameter) or domain
        if domain is None:
            continue
        stats = stats_from_row(row)
        for statistic, value in stats.items():
            if statistic == "sd":
                continue
            item = f"{parameter}.{statistic}" if parameter else statistic
            validate_scalar_in_domain(
                value, domain, f"{label} row {index} {item}"
            )
