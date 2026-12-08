"""Load and validate inputs for the bundled annual watershed formulations."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any, Dict, List
import numpy as np
from basin_bmp_sim.science.formulations.plet_rusle.parameters import PLET_PATHWAY_VALUES
from basin_bmp_sim.common.columns import COL_OID, COL_PID, COL_PATHWAY
from basin_bmp_sim.config.keys import (
    ci_get,
    CFG_BMP_EFFICIENCY,
    CFG_BMP_SEL,
    CFG_BMP_LIMIT_N,
    CFG_BMP_LIMIT_USD,
    CFG_CPS,
    CFG_N_SCENARIOS,
    CFG_PARALLEL,
    CFG_PARCELS,
    CFG_POLLUTANTS,
    CFG_RANDOM_SEED,
    CFG_LOAD_GENERATION,
    LOAD_MODE_STATISTICAL,
    LOAD_MODE_PLET_RUSLE,
    LOAD_GROUNDWATER_LOADS,
    LOAD_TREAT_GROUNDWATER_WITH_BMPS,
)
from basin_bmp_sim.config.annual.geopackage_schema import _validate_input_package_schema
from basin_bmp_sim.science.pollutants import normalize_pollutant_label
from basin_bmp_sim.common.logging import log_scope
from basin_bmp_sim.config.annual.settings import normalize_config, scientific_config, validate_config
from basin_bmp_sim.config.annual.tables import (
    _validate_explicit_references,
    _read_gpkg_input_table,
)
from basin_bmp_sim.config.annual import bmp_response, delivery, plet_rusle, spatial, statistical, strategy
from basin_bmp_sim.config.annual.scopes import load_scoped_input_tables


def _load_pollutants(cfg: Dict[str, Any]) -> List[str]:
    """Load pollutant names from configuration.

    Parameters
    ----------
    cfg : dict[str, Any]
        Configuration mapping.

    Returns
    -------
    list[str]
        Normalized pollutant names.

    Raises
    ------
    ValueError
        If the setting is absent/empty, a label is unsupported, or multiple
        labels normalize to the same pollutant.
    """
    pols = ci_get(cfg, CFG_POLLUTANTS)
    if isinstance(pols, str):
        pols = [pols]
    if not pols:
        raise ValueError(f"At least one {CFG_POLLUTANTS} value must be specified")
    normalized = [normalize_pollutant_label(p) for p in pols]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Pollutants contain duplicate normalized names")
    return normalized


def _load_cps(cfg: Dict[str, Any]) -> List[int]:
    """Load CPS codes while rejecting booleans, fractions, and non-finite values.

    Parameters
    ----------
    cfg : mapping
        Native configuration containing ``cps`` as a scalar code or sequence of
        codes.

    Returns
    -------
    list of int
        Unique finite integer conservation-practice codes in configuration
        order; positivity is not enforced by this helper.
    """
    cps = ci_get(cfg, CFG_CPS)
    if isinstance(cps, (int, float, np.integer, np.floating)) and not isinstance(cps, (bool, np.bool_)):
        cps = [cps]
    if not isinstance(cps, (list, tuple)) or not cps:
        raise ValueError("At least one cps code must be specified")
    result: List[int] = []
    for index, value in enumerate(cps):
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"cps[{index}] must be a finite integer, not a boolean")
        try:
            numeric = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"cps[{index}]={value!r} must be a finite integer") from exc
        if not np.isfinite(numeric) or not numeric.is_integer():
            raise ValueError(f"cps[{index}]={value!r} must be a finite integer")
        result.append(int(numeric))
    if len(set(result)) != len(result):
        raise ValueError("cps contains duplicate codes")
    return result


def load_and_validate_all(cfg: Dict[str, Any], logger: Any, *, include_strategy: bool = True) -> Dict[str, Any]:
    """Load validated scientific inputs and optionally implementation inputs.

    Fixed-inventory evaluation sets include_strategy=False: selection and cost
    data are not read. Scientific coverage still uses the modeled domain.

    Parameters
    ----------
    cfg : dict[str, Any]
        Scenario configuration mapping.
    logger : Any
        Logger used for progress reporting.
    include_strategy : bool
        Whether to load placement-selection and economic inputs in addition to
        the scientific inputs.

    Returns
    -------
    dict[str, Any]
        Data bundle containing the validated inputs and derived lookup
        structures required by the model.

    Raises
    ------
    ValueError
        If configuration values are invalid or required inputs are missing.
    FileNotFoundError
        If a configured input file does not exist.
    """
    if include_strategy:
        normalize_config(cfg)
    else:
        cfg = scientific_config(cfg)
    validate_config(cfg)
    logger.info("Loading and validating input datasets")
    with log_scope(logger=logger):
        domain = spatial._load_domain(cfg, logger)
        parcels = spatial._load_parcels(cfg, domain, logger)

        # Wildcard delivery inputs and network validation use the same source edges.
        @cache
        def read_parcel_outlets():
            """Read and cache the parcel-to-outlet edges for this input load.

            Returns
            -------
            pandas.DataFrame
                Normalized source parcel-to-outlet relationship table, cached for all
                consumers within this input load.
            """
            return spatial._load_parcel_outlets(cfg, logger)

        input_tables = load_scoped_input_tables(
            cfg, parcels, logger, _read_gpkg_input_table,
            include_strategy=include_strategy, read_parcel_outlets=read_parcel_outlets,
        )
        input_kwargs = {"input_tables": input_tables} if input_tables is not None else {}

        up = spatial._load_parcel_graph(cfg, logger)
        parcel_outlets = read_parcel_outlets()
        sel = (strategy._load_parcel_selection(cfg, parcels, logger, **input_kwargs)
               if include_strategy else None)

        parcel_ids = [int(pid) for pid in parcels[COL_PID].tolist()]
        source_parcel_ids = [
            int(pid) for pid in parcels.attrs.get("source_pid_universe", parcel_ids)
        ]
        parcel_down_map = spatial._build_parcel_down_map(
            up, parcel_ids, source_parcel_ids=source_parcel_ids, logger=logger
        )

        parcel_out_map = spatial.build_parcel_outlet_map(
            parcel_outlets, parcel_ids, source_parcel_ids, parcel_down_map, logger,
        )

        pollutants = _load_pollutants(cfg)
        cps = _load_cps(cfg)
        selection_path = ci_get(cfg, CFG_BMP_SEL)
        bmp_selection_table = (strategy.load_bmp_selection_probabilities(selection_path, cps, logger)
                               if include_strategy and selection_path else None)

        load_generation = ci_get(cfg, CFG_LOAD_GENERATION) or {}
        if not isinstance(load_generation, dict):
            raise ValueError("load_generation must be a mapping")
        load_generation = {str(k).lower(): v for k, v in load_generation.items()}
        if "mode" not in load_generation or load_generation["mode"] is None:
            load_generation["mode"] = LOAD_MODE_STATISTICAL
        load_mode = str(load_generation["mode"]).strip().lower()
        if load_mode not in {LOAD_MODE_STATISTICAL, LOAD_MODE_PLET_RUSLE}:
            raise ValueError(f"Unsupported load_generation mode: {load_mode}")
        load_generation["mode"] = load_mode
        if "pathway_mode" in load_generation:
            raise ValueError(
                "load_generation.pathway_mode has been removed; "
                "plet_rusle mode always derives pathway loads from PLET/RUSLE inputs"
            )
        _validate_input_package_schema(cfg, load_mode, logger, include_strategy=include_strategy, **input_kwargs)

        outlet_loc = spatial._load_outlet_loc(cfg, domain, logger)
        valid_oids = set(outlet_loc[COL_OID].astype(str))
        referenced_oids = {oid for values in parcel_out_map.values() for oid in values}
        unknown_oids = sorted(referenced_oids - valid_oids)
        if unknown_oids:
            raise ValueError(
                "parcel_outlets references outlet IDs not found in outlets layer: "
                f"{unknown_oids[:10]}"
            )
        outlet_target, outlet_mean = delivery.load_outlet_statistics(cfg, logger) if include_strategy else (None, None)
        for label, table in (("outlet_stats.target", outlet_target), ("outlet_stats.mean", outlet_mean)):
            if table is not None:
                _validate_explicit_references(
                    table[COL_OID].tolist(), valid_oids, label=label, allow_default=False
                )

        supplied_legacy_groundwater_keys = (
            LOAD_GROUNDWATER_LOADS in load_generation
            or LOAD_TREAT_GROUNDWATER_WITH_BMPS in load_generation
        )
        if LOAD_GROUNDWATER_LOADS not in load_generation or load_generation[LOAD_GROUNDWATER_LOADS] is None:
            load_generation[LOAD_GROUNDWATER_LOADS] = False
        groundwater_loads = bool(load_generation[LOAD_GROUNDWATER_LOADS])
        if LOAD_TREAT_GROUNDWATER_WITH_BMPS not in load_generation or load_generation[LOAD_TREAT_GROUNDWATER_WITH_BMPS] is None:
            load_generation[LOAD_TREAT_GROUNDWATER_WITH_BMPS] = False
        treat_groundwater_with_bmps = bool(load_generation[LOAD_TREAT_GROUNDWATER_WITH_BMPS])
        load_generation[LOAD_GROUNDWATER_LOADS] = groundwater_loads
        load_generation[LOAD_TREAT_GROUNDWATER_WITH_BMPS] = treat_groundwater_with_bmps
        if load_mode == LOAD_MODE_PLET_RUSLE and supplied_legacy_groundwater_keys:
            logger.verbose(
                "plet_rusle now always estimates lookup-derived subsurface loads; "
                "groundwater_loads/treat_groundwater_with_bmps do not alter pathway generation. "
                "Subsurface BMP treatment is controlled by the subsurface efficiency."
            )

        if ci_get(cfg, CFG_BMP_EFFICIENCY) is None:
            raise ValueError("bmp_efficiency is required")
        bmp_eff = bmp_response._load_bmp_efficiency(
            cfg, cps, pollutants, logger,
        )
        bmp_cost = strategy._load_bmp_cost(cfg, cps, logger) if include_strategy else None

        if load_mode == LOAD_MODE_PLET_RUSLE:
            plet_tables, hydrology_lookup = plet_rusle.load_plet_rusle_tables(
                cfg, parcel_ids, pollutants, logger, selection=sel, input_tables=input_tables,
            )
            load_generation["_hydrology_lookup_table"] = hydrology_lookup
            pollutant_load_rate = None
            pathways = list(PLET_PATHWAY_VALUES)
            pollutant_load_rate_is_aggregate = False
            pollutant_load_rate_pathway_fractions: Dict[str, float] = {}
            bmp_eff = bmp_response._complete_plet_bmp_efficiency_coverage(bmp_eff, cps, pollutants, logger)
        else:
            plet_tables = dict(
                plet_inputs=None, rusle_inputs=None,
                pollutant_concentrations=None, groundwater_concentrations=None,
            )
            pollutant_load_rate = statistical._load_pollutant_load_rate(
                cfg, parcels, pollutants, logger, **input_kwargs,
            )
            load_rate_pathways, pollutant_load_rate_is_aggregate = statistical.validate_statistical_load_rates(
                pollutant_load_rate, parcels, pollutants
            )
            if pollutant_load_rate_is_aggregate:
                if COL_PATHWAY in bmp_eff.columns:
                    pathways = list(dict.fromkeys(bmp_eff[COL_PATHWAY].astype(str).tolist()))
                else:
                    pathways = ["surface"]
                pollutant_load_rate_pathway_fractions = statistical._resolve_aggregate_pathway_fractions(
                    cfg, load_generation, pathways
                )
            else:
                pathways = load_rate_pathways
                pollutant_load_rate_pathway_fractions = {}
            bmp_eff = bmp_response.validate_statistical_efficiency_coverage(
                bmp_eff, cps, pollutants, pathways
            )

        # Optional dedicated AFO GeoPackage keeps operation-to-field relations
        # separate from canonical per-variable parcel input_* tables.
        afo_inputs = None
        feedlot_bmp_cps = []
        afo_path = ci_get(cfg, "animal_operations")
        if afo_path is not None:
            manure_cfg = ci_get(cfg, "manure_loading") or {}
            if not isinstance(manure_cfg, dict):
                raise ValueError("manure_loading must be a mapping")
            method = str(ci_get(manure_cfg, "method") or "concentration_increment").lower()
            surface_pathway = str(ci_get(manure_cfg, "surface_pathway") or "surface")
            if method == "concentration_increment" and load_mode != LOAD_MODE_PLET_RUSLE:
                raise ValueError("concentration_increment manure loading is PLET-only; use mass_based with statistical mode")
            if method == "mass_based" and not {"TN", "TP"}.issubset(set(pollutants)):
                raise ValueError("mass_based manure loading requires both TN and TP pollutants")
            excretion_path = ci_get(manure_cfg, "excretion_factors")
            if excretion_path is not None and method != "mass_based":
                raise ValueError("manure_loading.excretion_factors requires method: mass_based")
            if excretion_path is not None and (
                not isinstance(excretion_path, (str, Path)) or not str(excretion_path).strip()
            ):
                raise ValueError("manure_loading.excretion_factors must be a nonblank CSV path")
            feedlot_bmp_cps = [int(c) for c in (ci_get(cfg, "feedlot_bmp_cps") or [])]
            if len(set(feedlot_bmp_cps)) != len(feedlot_bmp_cps) or not set(feedlot_bmp_cps).issubset(set(cps)):
                raise ValueError("feedlot_bmp_cps must be distinct CPS codes present in cps")
            if set(feedlot_bmp_cps).intersection({412, 656, 657}):
                raise ValueError("feedlot_bmp_cps cannot include buffer or wetland CPS")
            from basin_bmp_sim.config.annual.afo import load_afo_inputs
            afo_inputs = load_afo_inputs(
                afo_path, parcels, pollutants, method=method, mode=load_mode,
                pathways=pathways, surface_pathway=surface_pathway,
                parcel_path=ci_get(cfg, CFG_PARCELS),
                excretion_factors_path=excretion_path,
                runoff_adjusted_export=ci_get(manure_cfg, "runoff_adjusted_export")
                if "runoff_adjusted_export" in manure_cfg else False,
                reference_runoff_mm=ci_get(manure_cfg, "reference_runoff_mm"),
                feedlot_bmp_cps=feedlot_bmp_cps,
                include_cost_dimensions=include_strategy,
            )
            # Reject incomplete feedlot length-based costing at input load time,
            # before a Monte Carlo worker ever selects the practice.
            if bmp_cost is not None and not bmp_cost.empty and feedlot_bmp_cps:
                from basin_bmp_sim.bmp_generation.costs import _canonical_cost_unit
                for c in feedlot_bmp_cps:
                    cost_rows = bmp_cost[bmp_cost["cps"].astype(int) == c]
                    if not any(_canonical_cost_unit(row.get("unit")) == "usd/m"
                               for _, row in cost_rows.iterrows()):
                        continue
                    dims = afo_inputs.get("feedlot_cost_dimensions", {})
                    for operation in afo_inputs["operations"]:
                        if "cost_length_m" not in dims.get((str(operation["afo_id"]), c), {}):
                            raise ValueError(
                                f"Feedlot CPS {c} uses USD/m costs: "
                                f"afo_feedlot_bmp_cost_dimensions requires cost_length_m "
                                f"for operation {operation['afo_id']!r}"
                            )
        elif ci_get(cfg, "feedlot_bmp_cps") or ci_get(cfg, "manure_loading"):
            raise ValueError("feedlot_bmp_cps and manure_loading require animal_operations")

        delivery_ratios = delivery._load_delivery_ratios(
            cfg, logger, parcel_outlets=parcel_outlets, **input_kwargs,
        )
        delivery_ratios = delivery._complete_delivery_ratio_defaults(delivery_ratios, parcel_out_map)

        avg_area_ha = float(parcels["area_ha"].mean())
        avg_perim_m = float(parcels["perim_m"].mean())

        logger.info("Input validation complete; assembling data payload")

    return dict(
        parcels=parcels,
        afo_inputs=afo_inputs,
        feedlot_bmp_cps=feedlot_bmp_cps,
        parcel_p=sel,
        parcel_down_map=parcel_down_map,
        parcel_out_map=parcel_out_map,
        pollutants=pollutants,
        cps=cps,
        outlet_loc=outlet_loc,
        outlet_target=outlet_target,
        outlet_mean=outlet_mean,
        bmp_eff=bmp_eff,
        bmp_selection_table=bmp_selection_table,
        bmp_cost=bmp_cost,
        pollutant_load_rate=pollutant_load_rate,
        delivery_ratios=delivery_ratios,
        load_generation=load_generation,
        **plet_tables,
        pathways=pathways,
        pollutant_load_rate_pathway_fractions=pollutant_load_rate_pathway_fractions,
        pollutant_load_rate_is_aggregate=pollutant_load_rate_is_aggregate,
        bmp_limit_n=ci_get(cfg, CFG_BMP_LIMIT_N),
        bmp_limit_usd=ci_get(cfg, CFG_BMP_LIMIT_USD),
        n_scenarios=int(ci_get(cfg, CFG_N_SCENARIOS)),
        random_seed=ci_get(cfg, CFG_RANDOM_SEED),
        avg_area_ha=avg_area_ha,
        avg_perim_m=avg_perim_m,
        parallel=ci_get(cfg, CFG_PARALLEL),
    )
