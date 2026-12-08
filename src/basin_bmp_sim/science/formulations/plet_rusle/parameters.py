"""Parameter names, class labels, defaults and parcel overrides for PLET/RUSLE."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Sequence, Union

from basin_bmp_sim.common.columns import COL_PID

if TYPE_CHECKING:
    import pandas as pd


PLET_REQUIRED_PARAMETERS = frozenset({"land_cover"})

# PLET/RUSLE parameter schema and lookup metadata
PLET_CLASSIFICATION_PARAMETERS = ("land_cover", "hsg")
PLET_LAND_COVERS = ("urban", "cropland", "pastureland", "forest", "user_defined")
PLET_HSG_VALUES = ("A", "B", "C", "D")
PLET_DERIVED_PARAMETERS = ("cn", "infiltration_fraction")
PLET_REQUIRED_INPUTS = (
    "rain_days",
    "runoff_day_fraction",
    "land_cover",
    "hsg",
)
PLET_PRECIPITATION_INPUT_ALTERNATIVES = (
    ("avg_rain_in",),
    ("annual_precip_in", "rain_correction_fraction"),
)
PLET_REQUIRED_RESOLVED_INPUTS = (
    "rain_days",
    "runoff_day_fraction",
    "cn",
    "infiltration_fraction",
)
RUSLE_REQUIRED_INPUTS = ("r", "k", "ls", "c", "p")
PLET_LAND_COVER_ALIASES = {
    "urban": "urban",
    "developed": "urban",
    "cropland": "cropland",
    "crop": "cropland",
    "row_crop": "cropland",
    "row_crops": "cropland",
    "pasture": "pastureland",
    "pastureland": "pastureland",
    "forest": "forest",
    "forested": "forest",
    "woodland": "forest",
    "woods": "forest",
    "user_defined": "user_defined",
    "userdefined": "user_defined",
}
PLET_PARAMETER_ALIASES = {
    "annual_rainfall_in": "annual_precip_in",
    "avg_rain": "avg_rain_in",
    "average_rain": "avg_rain_in",
    "average_rain_in": "avg_rain_in",
    "average_rainfall": "avg_rain_in",
    "average_rainfall_in": "avg_rain_in",
    "annual_precipitation_in": "annual_precip_in",
    "ar": "annual_precip_in",
    "rdays": "rain_days",
    "rainfall_correction": "rain_correction_fraction",
    "rcor": "rain_correction_fraction",
    "rain_day_correction": "runoff_day_fraction",
    "rdcor": "runoff_day_fraction",
    "curve_number": "cn",
    "land_use": "land_cover",
    "landuse": "land_cover",
    "land_cover_class": "land_cover",
    "land_cover_classification": "land_cover",
    "hydrologic_soil_group": "hsg",
    "soil_hydrologic_group": "hsg",
    "soil_group": "hsg",
    "hsg_classification": "hsg",
    "shg": "hsg",
    "initial_abstraction_ratio": "ia_ratio",
    "alpha": "ia_ratio",
    "rusle_r": "r",
    "rusle_k": "k",
    "rusle_ls": "ls",
    "rusle_c": "c",
    "rusle_p": "p",
    "delivery_ratio": "sdr",
    "sediment_delivery_ratio": "sdr",
    "soil_n_percent": "sediment_n_pct",
    "soil_p_percent": "sediment_p_pct",
    "enrichment": "enrichment_ratio",
    "infiltration_frac": "infiltration_fraction",
    "infiltration_factor": "infiltration_fraction",
    "gw_infiltration_fraction": "infiltration_fraction",
    "groundwater_infiltration_fraction": "infiltration_fraction",
    "shallow_subsurface_fraction": "fraction_subsurface_shallow",
    "fraction_shallow_subsurface": "fraction_subsurface_shallow",
    "subsurface_shallow_fraction": "fraction_subsurface_shallow",
}

RUSLE_PARAMETER_NAMES = (
    "r", "k", "ls", "c", "p", "sdr",
    "sediment_n_pct", "sediment_p_pct", "enrichment_ratio",
)

PLET_PATHWAY_VALUES = ("surface", "subsurface")

def canonical_parameter_name(value: Any) -> str:
    """Normalize an input parameter label to the internal canonical name.

    The loader accepts multiple spellings and aliases for user-authored input
    tables. This helper collapses those variants to a single lowercase,
    underscore-delimited key so the rest of the module can work with one
    consistent naming scheme.

    Parameters
    ----------
    value : Any
        Raw parameter name from an input table.

    Returns
    -------
    str
        Canonical parameter name.
    """

    label = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    return PLET_PARAMETER_ALIASES.get(label, label)


def normalize_plet_land_cover(value: Any) -> str:
    """Normalize a PLET land-cover classification.

    Parameters
    ----------
    value : Any
        Raw land-cover label from a PLET input row.

    Returns
    -------
    str
        One of the canonical values in ``PLET_LAND_COVERS``.

    Raises
    ------
    ValueError
        If the classification is empty or is not represented in PLET's
        reference curve-number table.
    """

    label = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    canonical = PLET_LAND_COVER_ALIASES.get(label)
    if canonical is None:
        allowed = ", ".join(PLET_LAND_COVERS)
        raise ValueError(
            f"Unsupported PLET land_cover classification {value!r}; "
            f"expected one of: {allowed}"
        )
    return canonical


def normalize_plet_hsg(value: Any) -> str:
    """Normalize a PLET hydrologic soil group classification.

    Parameters
    ----------
    value : Any
        Raw hydrologic soil group label.

    Returns
    -------
    str
        One of ``A``, ``B``, ``C``, or ``D``.

    Raises
    ------
    ValueError
        If the supplied value is not a single PLET HSG class.
    """

    label = str(value).strip().upper()
    if label not in PLET_HSG_VALUES:
        raise ValueError(
            f"Unsupported PLET hsg classification {value!r}; expected one of: "
            f"{', '.join(PLET_HSG_VALUES)}"
        )
    return label


def _plet_parameter_defaults(pollutants: Sequence[str]) -> Dict[str, float]:
    """Return the centralized PLET/RUSLE parameter defaults.

    Parameters
    ----------
    pollutants : Sequence[str]
        Pollutant names in model order.

    Returns
    -------
    Dict[str, float]
        Centralized default PLET/RUSLE parameter values.
    """
    defaults: Dict[str, float] = {
        # Required PLET inputs are intentionally excluded. Missing required
        # variables must fail validation rather than being synthesized.
        "ia_ratio": 0.0,
        "runoff_multiplier": 1.0,
        "groundwater_multiplier": 1.0,
        "sediment_multiplier": 1.0,
        "sediment_delivery_multiplier": 1.0,
        "enrichment_ratio": 2.0,
        "sediment_n_pct": 0.0,
        "sediment_p_pct": 0.0,
    }
    for pollutant in pollutants:
        defaults[f"load_multiplier_{str(pollutant).lower()}"] = 1.0
    return defaults


def apply_plet_parameter_defaults(
    parameters: Mapping[str, Any],
    pollutants: Sequence[str] = (),
) -> Dict[str, Any]:
    """Return a parameter mapping with centralized PLET/RUSLE defaults applied.

    Parameters
    ----------
    parameters : Mapping[str, Any]
        Model parameter values keyed by canonical parameter name.
    pollutants : Sequence[str]
        Pollutant names in model order.

    Returns
    -------
    Dict[str, Any]
        Parameter mapping with centralized defaults applied.
    """
    out = dict(parameters)
    for parameter, value in _plet_parameter_defaults(pollutants).items():
        if parameter not in out or out[parameter] is None:
            out[parameter] = value
    return out


def _rows_for_pid(table: Optional[pd.DataFrame], pid: Union[int, str]) -> List[pd.Series]:
    """Resolve NULL default rows plus parcel-specific overrides for one parcel.

    Parameters
    ----------
    table : pandas.DataFrame or None
        Long-form parameter table containing ``pid``; null-PID rows provide
        defaults and exact PID rows provide overrides.
    pid : int or str
        Parcel identifier whose default and overriding parameter rows are
        requested.

    Returns
    -------
    List[pd.Series]
        One effective row per canonical parameter, with parcel-specific rows
        taking precedence over matching NULL-PID defaults.
    """
    if table is None or table.empty:
        return []

    import pandas as pd

    default_rows = table[table[COL_PID].isna()]
    try:
        target_pid = int(pid)
        numeric_pids = pd.to_numeric(table[COL_PID], errors="coerce")
        exact_rows = table[table[COL_PID].notna() & (numeric_pids == target_pid)]
    except (TypeError, ValueError):
        exact_rows = table[
            table[COL_PID].notna() & (table[COL_PID].astype(str) == str(pid))
        ]
    combined = pd.concat([default_rows, exact_rows], ignore_index=True)
    if combined.empty:
        return []
    combined = combined.assign(
        _canonical_parameter=combined["parameter"].map(canonical_parameter_name)
    )
    combined = combined.drop_duplicates(subset=["_canonical_parameter"], keep="last")
    return [row for _, row in combined.iterrows()]
