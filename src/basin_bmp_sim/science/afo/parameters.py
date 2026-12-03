"""Reference species and empirical feedlot and manure parameters."""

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
