"""Defaults, path resolution, normalization and validation for bundled annual runs."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Union

from basin_bmp_sim.common.parameter_bounds import (
    FRACTION_DOMAIN,
    NONNEGATIVE_DOMAIN,
    POSITIVE_DOMAIN,
    validate_scalar_in_domain,
)
from basin_bmp_sim.config.keys import (
    ci_get,
    CFG_BMP_FAIL_RATE,
    CFG_BMP_FAIL_REDUCTION,
    CFG_BMP_LIMIT_N,
    CFG_BMP_LIMIT_USD,
    CFG_BMP_SEL_PROB_VIA_COSTS,
    CFG_BUFFER_DEPTH_FT,
    CFG_DETERMINISTIC_BMP_DESIGN_PARAMETERS,
    CFG_DETERMINISTIC_BMP_TYPE_ORDER,
    CFG_DETERMINISTIC_PARCEL_ORDER,
    CFG_LOAD_GENERATION,
    CFG_N_SCENARIOS,
    CFG_OUTPUTS,
    CFG_PARALLEL,
    CFG_VERBOSE,
    CONFIG_PATH_KEYS,
    DEFAULT_BMP_FAIL_REDUCTION,
    DEFAULT_BUFFER_DEPTH_FT,
    LOAD_GENERATION_PATH_KEYS,
)


def _normalized_keys(mapping: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize keys without silently choosing among equivalent spellings.

    Parameters
    ----------
    mapping : mapping
        Configuration block whose keys are lowercased without changing the
        supplied values.

    Returns
    -------
    dict
        New mapping with lowercased keys and unchanged values; conflicting
        case-equivalent keys are rejected.
    """
    result = {}
    for key, value in mapping.items():
        canonical = str(key).lower()
        if canonical in result:
            raise ValueError(f"Duplicate configuration key {key!r} (case-insensitive)")
        result[canonical] = value
    return result


def _set_case_insensitive_default(mapping: Dict[str, Any], key: str, value: Any) -> None:
    """Set one input default while respecting existing case-insensitive keys.

    Parameters
    ----------
    mapping : dict
        Configuration mapping modified in place only when the requested case-
        insensitive field is missing or null.
    key : str
        Canonical configuration key to insert or match case-insensitively.
    value : object
        Default configuration value assigned when the existing field is absent
        or null.
    """
    matching_key = next((existing for existing in mapping if str(existing).lower() == key.lower()), None)
    if matching_key is None:
        mapping[key] = value
    elif mapping[matching_key] is None:
        mapping[matching_key] = value


def apply_config_defaults(cfg: Dict[str, Any]) -> None:
    """Apply all supported top-level configuration defaults in one place.

    Parameters
    ----------
    cfg : Dict[str, Any]
        Normalized model configuration mapping.
    """
    _set_case_insensitive_default(cfg, CFG_N_SCENARIOS, 1)
    _set_case_insensitive_default(cfg, CFG_OUTPUTS, "./outputs")
    _set_case_insensitive_default(cfg, CFG_VERBOSE, False)
    _set_case_insensitive_default(cfg, CFG_BUFFER_DEPTH_FT, DEFAULT_BUFFER_DEPTH_FT)
    _set_case_insensitive_default(cfg, CFG_BMP_SEL_PROB_VIA_COSTS, False)
    _set_case_insensitive_default(cfg, CFG_BMP_FAIL_RATE, 0.0)
    _set_case_insensitive_default(cfg, CFG_BMP_FAIL_REDUCTION, DEFAULT_BMP_FAIL_REDUCTION)
    _set_case_insensitive_default(cfg, CFG_DETERMINISTIC_PARCEL_ORDER, False)
    _set_case_insensitive_default(cfg, CFG_DETERMINISTIC_BMP_TYPE_ORDER, False)
    _set_case_insensitive_default(cfg, CFG_DETERMINISTIC_BMP_DESIGN_PARAMETERS, False)
    _set_case_insensitive_default(cfg, CFG_PARALLEL, {"n_jobs": 1})
    _set_case_insensitive_default(cfg, CFG_LOAD_GENERATION, {})


def _resolve_config_path_value(value: Any, base_dir: Path) -> Any:
    """Resolve one configured filesystem path relative to a config directory.

    Scalar paths and sequences of paths are supported. Non-path values are
    returned unchanged so this helper can be applied only to known path keys.

    Parameters
    ----------
    value : str, pathlib.Path, sequence or object
        Configured path scalar or list; nonpath inline values pass through
        unchanged.
    base_dir : Path
        Base directory used to resolve relative input paths.

    Returns
    -------
    str, list or object
        Absolute path text, a list of recursively resolved path values, or the
        unchanged value when it is not a supported path representation.
    """
    if value is None:
        return None
    if isinstance(value, (str, Path)):
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = base_dir / path
        return str(path.resolve())
    if isinstance(value, list):
        return [_resolve_config_path_value(item, base_dir) for item in value]
    if isinstance(value, tuple):
        return tuple(_resolve_config_path_value(item, base_dir) for item in value)
    return value


def resolve_config_paths(cfg: Dict[str, Any], config_path: Union[str, Path]) -> Dict[str, Any]:
    """Resolve configured file locations against the YAML file's directory.

    This removes any dependency on the process working directory. Resolution
    happens once in the parent process, before inputs are loaded and before
    parallel scenario workers are launched. Absolute paths are preserved.

    Parameters
    ----------
    cfg : dict[str, Any]
        Normalized model configuration.
    config_path : str or pathlib.Path
        Path to the YAML file that supplied ``cfg``.

    Returns
    -------
    dict[str, Any]
        The same mapping object with known path-valued entries resolved to
        absolute paths.
    """
    config_file = Path(config_path).expanduser().resolve()
    base_dir = config_file.parent

    for key in CONFIG_PATH_KEYS:
        value = ci_get(cfg, key)
        if value is not None:
            cfg[key] = _resolve_config_path_value(value, base_dir)

    load_generation = ci_get(cfg, CFG_LOAD_GENERATION)
    if isinstance(load_generation, dict):
        normalized_load_generation = _normalized_keys(load_generation)
        load_generation.clear()
        load_generation.update(normalized_load_generation)
        for key in LOAD_GENERATION_PATH_KEYS:
            if key in load_generation and load_generation[key] is not None:
                load_generation[key] = _resolve_config_path_value(
                    load_generation[key], base_dir
                )

    manure_loading = ci_get(cfg, "manure_loading")
    if isinstance(manure_loading, dict):
        normalized_manure_loading = _normalized_keys(manure_loading)
        manure_loading.clear()
        manure_loading.update(normalized_manure_loading)
        if manure_loading.get("excretion_factors") is not None:
            manure_loading["excretion_factors"] = _resolve_config_path_value(
                manure_loading["excretion_factors"], base_dir
            )

    return cfg


def normalize_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize configuration keys and apply centralized defaults in place.

    Parameters
    ----------
    cfg : dict[str, Any]
        Raw configuration mapping, typically returned by
        :func:`basin_bmp_sim.common.io.read_config`.

    Returns
    -------
    dict[str, Any]
        The same mapping object after top-level key normalization and default
        application.
    """
    normalized = _normalized_keys(cfg)
    cfg.clear()
    cfg.update(normalized)
    apply_config_defaults(cfg)
    for namespace in (CFG_LOAD_GENERATION, "manure_loading"):
        value = cfg.get(namespace)
        if isinstance(value, dict):
            cfg[namespace] = _normalized_keys(value)
    parallel = ci_get(cfg, CFG_PARALLEL)
    if isinstance(parallel, dict):
        normalized_parallel = _normalized_keys(parallel)
        parallel.clear()
        parallel.update(normalized_parallel)
        if "n_jobs" not in parallel or parallel["n_jobs"] is None:
            parallel["n_jobs"] = 1
    return cfg


def scientific_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Return the native configuration used for fixed-inventory evaluation.

    Implementation strategy and driver settings do not determine the response
    to a fixed physical inventory. Keep unknown keys so native validation still
    diagnoses spelling errors, and retain scientific settings such as failure
    probabilities, model formulation and AFO source definitions.

    Parameters
    ----------
    cfg : mapping
        Native annual model configuration with resolved input paths and the
        scientific settings required by this loader or evaluator.

    Returns
    -------
    dict
        Independent normalized configuration with physical-generation controls
        removed and scientific evaluation defaults installed.
    """
    result = _normalized_keys(cfg)
    for key in ("bmp_cost", "bmp_sel", "bmp_sel_prob_via_costs", "bmp_limit_n",
                "bmp_limit_usd", "deterministic_parcel_order", "deterministic_bmp_type_order",
                "deterministic_bmp_design_parameters", "buffer_depth_ft", "n_scenarios",
                "parallel", "random_seed", "outputs"):
        result.pop(key, None)
    return normalize_config(result)


def validate_config(cfg: Dict[str, Any]) -> None:
    """Validate configuration values after defaults and normalization are applied.

    Parameters
    ----------
    cfg : dict[str, Any]
        Normalized model configuration mapping.

    Raises
    ------
    ValueError
        If a configuration value is non-finite, non-integral where an integer
        is required, or outside its allowed physical range.
    """
    legacy_top_level = {
        "outlet_loc", "parcel_out", "parcel_down", "parcel_p",
        "pollutant_load_rate", "delivery_ratios", "outlet_target", "outlet_mean",
    }
    supplied_legacy = sorted(key for key in legacy_top_level if ci_get(cfg, key) is not None)
    if supplied_legacy:
        raise ValueError(
            "Legacy per-file parcel/outlet configuration keys are no longer supported: "
            f"{supplied_legacy}. Use the consolidated 'parcels' and 'outlets' GeoPackages."
        )
    normalized_top_keys = {str(key).lower() for key in cfg}
    if "input_distributions" in normalized_top_keys:
        raise ValueError(
            "input_distributions is no longer supported; define each fixed value or "
            "distribution directly on its model input row"
        )

    load_generation = ci_get(cfg, "load_generation")
    if isinstance(load_generation, dict):
        if any(str(key).lower() == "input_distributions" for key in load_generation):
            raise ValueError(
                "load_generation.input_distributions is no longer supported; define each "
                "distribution directly on its model input row"
            )
        legacy_load_keys = {"plet_inputs", "rusle_inputs", "pollutant_concentrations", "groundwater_concentrations", "hydrology_lookup"}
        supplied_load_legacy = sorted(
            key for key in legacy_load_keys if ci_get(load_generation, key) is not None
        )
        if supplied_load_legacy:
            raise ValueError(
                "Legacy load_generation file keys are no longer supported: "
                f"{supplied_load_legacy}. Store each variable in its dedicated input_* table in parcels.gpkg."
            )

    allowed_top_level = {
        "domain", "parcels", "huc_parameters", "outlets", "pollutants", "cps",
        "animal_operations", "feedlot_bmp_cps", "manure_loading",
        "bmp_efficiency", "bmp_cost", "bmp_sel", "n_scenarios",
        "bmp_limit_n", "bmp_limit_usd", "parallel", "random_seed",
        "outputs", "verbose", "buffer_depth_ft", "bmp_sel_prob_via_costs",
        CFG_DETERMINISTIC_PARCEL_ORDER, CFG_DETERMINISTIC_BMP_TYPE_ORDER,
        CFG_DETERMINISTIC_BMP_DESIGN_PARAMETERS,
        "load_generation", "simulation", "bmp_fail_rate",
        "bmp_fail_reduction", "pollutant_load_rate_pathway_fractions",
        "pollutant_load_rate_frac_surface", "pollutant_load_rate_frac_shallow",
    }
    unknown_top = sorted(str(key) for key in cfg if str(key).lower() not in allowed_top_level and str(key).lower() not in legacy_top_level)
    if unknown_top:
        raise ValueError(f"Unknown configuration key(s): {unknown_top}")
    from basin_bmp_sim.science.formulations.registry import validate_formulation_selection
    validate_formulation_selection(cfg)

    value = ci_get(cfg, "huc_parameters")
    if value is not None and (not isinstance(value, (str, Path)) or not str(value).strip()):
        raise ValueError("huc_parameters must be one GeoPackage path")

    if isinstance(load_generation, dict):
        allowed_load_generation = {
            "mode", "groundwater_loads", "treat_groundwater_with_bmps",
            "pollutant_load_rate_pathway_fractions", "pathway_mode",
        }
        unknown_load = sorted(
            str(key) for key in load_generation
            if str(key).lower() not in allowed_load_generation
            and str(key).lower() not in {"plet_inputs", "rusle_inputs", "pollutant_concentrations", "groundwater_concentrations", "hydrology_lookup"}
        )
        if unknown_load:
            raise ValueError(f"Unknown load_generation key(s): {unknown_load}")

    n_scenarios_raw = ci_get(cfg, CFG_N_SCENARIOS)
    n_scenarios = validate_scalar_in_domain(
        n_scenarios_raw, POSITIVE_DOMAIN, CFG_N_SCENARIOS
    )
    if not float(n_scenarios).is_integer():
        raise ValueError(f"{CFG_N_SCENARIOS} must be an integer >= 1")

    validate_scalar_in_domain(
        ci_get(cfg, CFG_BUFFER_DEPTH_FT), POSITIVE_DOMAIN, CFG_BUFFER_DEPTH_FT
    )
    validate_scalar_in_domain(
        ci_get(cfg, CFG_BMP_FAIL_RATE), FRACTION_DOMAIN, CFG_BMP_FAIL_RATE
    )
    validate_scalar_in_domain(
        ci_get(cfg, CFG_BMP_FAIL_REDUCTION), FRACTION_DOMAIN, CFG_BMP_FAIL_REDUCTION
    )
    deterministic_parcel_order = ci_get(cfg, CFG_DETERMINISTIC_PARCEL_ORDER)
    if (
        deterministic_parcel_order is not None
        and not isinstance(deterministic_parcel_order, bool)
    ):
        raise ValueError(f"{CFG_DETERMINISTIC_PARCEL_ORDER} must be a boolean")
    deterministic_bmp_type_order = ci_get(cfg, CFG_DETERMINISTIC_BMP_TYPE_ORDER)
    if (
        deterministic_bmp_type_order is not None
        and not isinstance(deterministic_bmp_type_order, bool)
    ):
        raise ValueError(f"{CFG_DETERMINISTIC_BMP_TYPE_ORDER} must be a boolean")
    deterministic_bmp_design_parameters = ci_get(cfg, CFG_DETERMINISTIC_BMP_DESIGN_PARAMETERS)
    if (
        deterministic_bmp_design_parameters is not None
        and not isinstance(deterministic_bmp_design_parameters, bool)
    ):
        raise ValueError(f"{CFG_DETERMINISTIC_BMP_DESIGN_PARAMETERS} must be a boolean")

    limit_n = ci_get(cfg, CFG_BMP_LIMIT_N)
    if limit_n is not None:
        numeric_limit_n = validate_scalar_in_domain(
            limit_n, NONNEGATIVE_DOMAIN, CFG_BMP_LIMIT_N
        )
        if not numeric_limit_n.is_integer():
            raise ValueError(f"{CFG_BMP_LIMIT_N} must be an integer >= 0")

    limit_usd = ci_get(cfg, CFG_BMP_LIMIT_USD)
    if limit_usd is not None:
        validate_scalar_in_domain(
            limit_usd, NONNEGATIVE_DOMAIN, CFG_BMP_LIMIT_USD
        )

    parallel = ci_get(cfg, CFG_PARALLEL)
    if not isinstance(parallel, dict):
        raise ValueError(f"{CFG_PARALLEL} must be a mapping")
    if "n_jobs" not in parallel or parallel["n_jobs"] is None:
        raise ValueError("parallel.n_jobs must be specified after configuration normalization")
    n_jobs = validate_scalar_in_domain(
        parallel["n_jobs"], POSITIVE_DOMAIN, "parallel.n_jobs"
    )
    if not n_jobs.is_integer():
        raise ValueError("parallel.n_jobs must be an integer >= 1")
