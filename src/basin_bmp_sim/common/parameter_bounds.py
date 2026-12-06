"""Finite numeric intervals used for validation and bounded sampling."""

from dataclasses import dataclass
import math
from typing import TYPE_CHECKING, Any, Optional, Sequence

if TYPE_CHECKING:
    import pandas as pd


@dataclass(frozen=True)
class ParameterBounds:
    """Allowed physical domain for a user-supplied numeric quantity."""

    low: Optional[float] = None
    high: Optional[float] = None
    low_inclusive: bool = True
    high_inclusive: bool = True

    def contains(self, value: float) -> bool:
        numeric = float(value)
        if not math.isfinite(numeric):
            return False
        if self.low is not None:
            if self.low_inclusive and numeric < self.low:
                return False
            if not self.low_inclusive and numeric <= self.low:
                return False
        if self.high is not None:
            if self.high_inclusive and numeric > self.high:
                return False
            if not self.high_inclusive and numeric >= self.high:
                return False
        return True

    def describe(self) -> str:
        if self.low is None and self.high is None:
            return "all finite values"
        if self.low is None:
            operator = "<=" if self.high_inclusive else "<"
            return f"{operator} {self.high:g}"
        if self.high is None:
            operator = ">=" if self.low_inclusive else ">"
            return f"{operator} {self.low:g}"
        left = "[" if self.low_inclusive else "("
        right = "]" if self.high_inclusive else ")"
        return f"{left}{self.low:g}, {self.high:g}{right}"


NONNEGATIVE_DOMAIN = ParameterBounds(low=0.0)
POSITIVE_DOMAIN = ParameterBounds(low=0.0, low_inclusive=False)
FRACTION_DOMAIN = ParameterBounds(low=0.0, high=1.0)
EFFICIENCY_DOMAIN = ParameterBounds(high=1.0)
PERCENT_DOMAIN = ParameterBounds(low=0.0, high=100.0)
CN_DOMAIN = ParameterBounds(low=0.0, high=100.0, low_inclusive=False)
IA_RATIO_DOMAIN = ParameterBounds(low=0.0, high=0.20)

_SAMPLING_KIND_PHYSICAL_DOMAINS: dict[str, ParameterBounds] = {
    "efficiency": EFFICIENCY_DOMAIN,
    "load_rate": NONNEGATIVE_DOMAIN,
    "nonnegative": NONNEGATIVE_DOMAIN,
    "fraction": FRACTION_DOMAIN,
    "cn": CN_DOMAIN,
    "ia_ratio": IA_RATIO_DOMAIN,
    "percent": PERCENT_DOMAIN,
    "positive": POSITIVE_DOMAIN,
}


def physical_domain_for_sampling_kind(kind: Optional[str]) -> Optional[ParameterBounds]:
    """Return the physical domain represented by a sampling semantic hint."""
    if kind is None:
        return None
    return _SAMPLING_KIND_PHYSICAL_DOMAINS.get(str(kind).strip().lower())


def validate_scalar_in_domain(value: Any, domain: ParameterBounds, label: str) -> float:
    """Validate one scalar against an explicit physical domain and return it."""
    try:
        numeric = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(numeric):
        raise ValueError(f"{label} must be finite")
    if not domain.contains(numeric):
        raise ValueError(
            f"{label}={numeric:g} is outside the allowed physical domain {domain.describe()}"
        )
    return numeric


def validate_numeric_columns_in_domain(
    df: "pd.DataFrame",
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
    import numpy as np
    import pandas as pd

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
