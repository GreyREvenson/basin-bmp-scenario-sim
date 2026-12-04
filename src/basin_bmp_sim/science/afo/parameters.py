"""Reference species and empirical feedlot and manure parameters."""

from math import isfinite
from typing import Any

AFO_FEEDLOT_CURVE_NUMBERS = (91.0, 92.0, 93.0, 94.0)
AFO_FEEDLOT_MAX_CONCENTRATIONS = {"TN": 1500.0, "TP": 300.0, "BOD": 2000.0}
AFO_SEASONAL_P_WEIGHTS = {"winter": 0.20, "spring": 0.15, "summer": 0.10, "fall": 0.05}
AFO_SPECIES_ALIASES = {
    "beef_steer": "beef",
    "beef_finishing": "beef",
    "dairy_cow": "dairy",
    "dairy_lactating": "dairy",
    "swine_grow_finish": "swine",
    "poultry_broiler": "broiler",
    "sheep_feeder": "sheep",
}
AFO_SPECIES = ("dairy", "beef", "veal", "swine", "sheep", "goat", "horse", "layer", "broiler", "turkey", "duck")
_EXCRETION_PARAMETERS = (
    "representative_mass_kg", "tn_kg_1000kg_day", "tp_kg_1000kg_day",
)


def _animal_species(value: Any) -> str:
    species = str(value).strip().lower()
    species = AFO_SPECIES_ALIASES.get(species, species)
    if species not in AFO_SPECIES:
        raise ValueError(f"Unknown AFO species {value!r}; expected one of {', '.join(AFO_SPECIES)}")
    return species


def _finite(value: Any, name: str, low: float = 0., high: float = float("inf")) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not isfinite(out) or not low <= out <= high:
        raise ValueError(f"{name} must be finite and in [{low}, {high}]")
    return out
