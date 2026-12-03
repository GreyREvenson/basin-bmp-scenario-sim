"""Execute native annual ensembles and publish their established diagnostics.

The general study workflow uses whole-inventory evaluators. This optional
native runner retains sequential annual generation, scientific response and
replay, including its historical uint32 child-seed and output conventions.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
from joblib import Parallel, delayed
from numpy.random import SeedSequence

from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord
from basin_bmp_sim.common.io import _write_parquet_atomic
from basin_bmp_sim.common.logging import make_worker_logger, log_scope
from basin_bmp_sim.analysis.annual.bmp_summaries import BMPSummaryCollector
from basin_bmp_sim.bmp_generation.annual_inputs import PreparedPlacementInputs
from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
from basin_bmp_sim.execution.annual.coordinator import AnnualRunCoordinator
from basin_bmp_sim.outputs.annual_trajectories import (
    collect_and_write_trajectories,
    XAXIS_COST,
    XAXIS_COUNT,
    YAXIS_MEAN,
    YAXIS_TARGET,
    YAXIS_TOTAL,
)
from basin_bmp_sim.science.annual.context import AnnualScientificContext
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs
from basin_bmp_sim.science.accounting.afo_accounting import (
    build_operation_budget_rows, build_load_component_rows,
)
from basin_bmp_sim.science.formulations.plet_rusle.diagnostics import build_parameter_diagnostics
from basin_bmp_sim.config.keys import CFG_BMP_COST, CFG_PARALLEL, CFG_VERBOSE
from basin_bmp_sim.domain.annual_input_keys import DATA_N_SCENARIOS, DATA_RANDOM_SEED
from basin_bmp_sim.outputs.annual_records import DIR_SCENARIO_METRICS


@dataclass(frozen=True)
class NativeAnnualInputs:
    """Prepared science and placement inputs shared by native workers."""

    science: PreparedAnnualInputs
    placement: PreparedPlacementInputs


class AnnualEnsembleRunner:
    """Schedule annual realizations using separately prepared native inputs."""

    def __init__(self, cfg, data, logger):
        self.cfg = cfg
        self.logger = logger
        self.n_scenarios = data.get(DATA_N_SCENARIOS)
        self.base_seed = data.get(DATA_RANDOM_SEED)
        science = PreparedAnnualInputs.from_loaded(cfg, data, logger)
        placement = PreparedPlacementInputs.from_loaded(cfg, data, science.pid_to_index, logger)
        self.prepared = NativeAnnualInputs(science, placement)

    def run_all_scenarios(self, *, replay_dir: Path | str | None = None) -> Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]:
        """Run all scenarios and return cross-scenario trajectory data.

        The method spawns workers when configured, executes each scenario,
        merges their plot records, and writes the canonical outlet trajectory
        parquet file.

        Returns
        -------
        dict[tuple[str, str, str, str], list[tuple[int, float, float]]]
            Plot records keyed by pollutant, outlet, x-axis, and y-axis.
        """
        if self.n_scenarios is None:
            raise ValueError("Native ensemble execution requires n_scenarios")
        n_scenarios = int(self.n_scenarios)
        parallel = dict(self.cfg.get(CFG_PARALLEL) or {})
        n_jobs = int(parallel["n_jobs"])

        ss = SeedSequence(self.base_seed)
        child_seeds = ss.spawn(n_scenarios)

        # Load and validate every requested replay artifact before launching
        # workers; no scenario is silently regenerated if a file is missing.
        if replay_dir is None:
            replay_scenarios = [None] * n_scenarios
        else:
            replay_root = Path(replay_dir)
            replay_scenarios = [
                AnnualReplayRecord.load(replay_root / f"s{sidx + 1}.json")
                for sidx in range(n_scenarios)
            ]
        from basin_bmp_sim.execution.output_safety import reserve_native_output, finish_native_output
        outputs_dir = reserve_native_output(self.cfg, n_scenarios=n_scenarios, replay_dir=replay_dir)
        self.logger.info(f"Running {n_scenarios} scenario(s) with n_jobs={n_jobs}")
        func = delayed(_run_one_scenario)
        results = Parallel(n_jobs=n_jobs)(
            func(self.prepared, self.cfg, sidx, int(child_seeds[sidx].generate_state(1)[0]),
                 outputs_dir, replay_scenarios[sidx])
            for sidx in range(n_scenarios)
        )

        # Results are collected and written by the driver's output manager.
        trajectories = collect_and_write_trajectories(
            results, outputs_dir, self.logger, write_parquet=_write_parquet_atomic
        )
        finish_native_output(outputs_dir, requested=n_scenarios, completed=len(results))
        return trajectories


def _run_one_scenario(
    shared: NativeAnnualInputs,
    cfg: Dict[str, Any],
    sidx: int,
    seed: int,
    outputs_dir: Path,
    scenario_definition: AnnualReplayRecord | None = None,
) -> Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]]:
    """Run one scenario and write its output files.

    Parameters
    ----------
    shared : NativeAnnualInputs
        Prepared scientific and placement inputs for this ensemble.
    cfg : dict[str, Any]
        Scenario configuration mapping.
    sidx : int
        Zero-based scenario index.
    seed : int
        Seed for the worker-specific random number generator.
    outputs_dir : pathlib.Path
        Directory where scenario outputs should be written.

    Returns
    -------
    dict[tuple[str, str, str, str], list[tuple[int, float, float]]]
        Plot records for the scenario.
    """
    sid = sidx + 1
    logger = make_worker_logger(
        outputs_dir,
        scenario_id=sid,
        verbose=bool(cfg[CFG_VERBOSE]),
    )
    ctx = AnnualScientificContext(cfg, shared.science, logger, seed)
    generation = AnnualPlacementContext(cfg, shared.science, shared.placement, logger, seed)

    with log_scope(label=f"scenario {sid}", logger=logger, level=logging.INFO):
        logger.info(f"=== scenario {sid} start ===")

        run = AnnualRunCoordinator.start(
            ctx, generation, cfg, logger, scenario_id=sid, seed=seed, replay=scenario_definition,
        )
        scientific_model = run.model
        baseline_load_rates = scientific_model.baseline_load_rates.copy()
        load_state = scientific_model.load_state
        response_state = scientific_model.response_state
        afo_assignments = scientific_model.afo_assignments
        manure_mass_ledger = scientific_model.manure_mass_ledger

        # Limits
        limit_n = cfg.get("bmp_limit_n",None)
        limit_usd = cfg.get("bmp_limit_usd",None)
        if limit_n is None and limit_usd is None:
            logger.warning("No BMP limits specified; setting bmp limit to 1 to prevent indefinite run")
            limit_n = 1
        total_cost = 0.0
        total_bmp = 0

        # Axes and record buffers
        x_axes: List[str] = [XAXIS_COUNT]
        if cfg.get(CFG_BMP_COST):
            x_axes.append(XAXIS_COST)
        y_axes: List[str] = [YAXIS_TOTAL]
        if ctx.outlet_target_map:
            y_axes.append(YAXIS_TARGET)
        if ctx.outlet_mean_map:
            y_axes.append(YAXIS_MEAN)

        records: Dict[Tuple[str, str, str, str], List[Tuple[int, float, float]]] = defaultdict(list)
        scenario_bmps: List[Dict[str, Any]] = []
        scenario_parcels: List[Dict[str, Any]] = []

        # Initialize summary collector once per scenario
        collector = BMPSummaryCollector(ctx.pollutants, scenario_id=sid)

        # The coordinator checked domain and replay identities before the
        # first placement. Scientific and physical requests use ordinary values.

        # Main loop: a parcel is sampled only while at least one CPS is selectable.
        while True:
            if limit_usd is not None and total_cost >= limit_usd:
                logger.info("BMP placement stopped: cost limit reached.")
                break
            if limit_n is not None and total_bmp >= limit_n:
                logger.info("BMP placement stopped: count limit reached.")
                break

            completed = run.next_bmp()
            if completed is None:
                logger.info("BMP placement stopped: no selectable parcel/CPS combinations remain.")
                break
            parcel_idx = completed.parcel_index
            pid = str(ctx.parcel_ids[parcel_idx])
            cps = completed.cps
            with log_scope(label=f"apply bmp cps={cps} pid={pid}", logger=logger):
                # Recovery, design and cost have completed in the native
                # scientific draw order. Collection remains driver-owned.
                total_bmp = completed.completed_count
                total_cost = completed.total_cost_usd
                bmp_rec = completed.bmp_record
                scenario_bmps.append(bmp_rec)
                collector.add_bmp_record(bmp_rec)
                cumul = completed.delivered_reductions
                for pol_idx, pol in enumerate(ctx.pollutants):
                    for oid_idx, oid in enumerate(ctx.outlet_oids):
                        for xax in x_axes:
                            for yax in y_axes:
                                xval = total_bmp if xax == XAXIS_COUNT else total_cost
                                if yax == YAXIS_TOTAL:
                                    yval = cumul[pol_idx, oid_idx]
                                elif yax == YAXIS_TARGET:
                                    tgt = ctx.outlet_target_map.get((str(oid), pol))
                                    yval = (cumul[pol_idx, oid_idx] / tgt * 100.0) if tgt is not None and tgt > 0 else 0.0
                                elif yax == YAXIS_MEAN:
                                    mu = ctx.outlet_mean_map.get((str(oid), pol))
                                    yval = (cumul[pol_idx, oid_idx] / mu * 100.0) if mu is not None and mu > 0 else 0.0
                                else:
                                    yval = 0.0
                                records[(pol, oid, xax, yax)].append((sid, xval, yval))

        # Native replay records contain physical choices and scientific draws;
        # writing them never samples RNGs or modifies modeled loads.
        run.completed_replay().save(
            outputs_dir / "scenario_definitions" / f"s{sid}.json"
        )

        # Realized operation-to-field allocations, independently auditable for
        # deterministic and stochastic location assumptions.
        if afo_assignments:
            allocation_dir = outputs_dir / "afo_manure_assignments"
            allocation_dir.mkdir(parents=True, exist_ok=True)
            _write_parquet_atomic(
                pd.DataFrame([dict(scenario=sid, **rec) for rec in afo_assignments]),
                allocation_dir / f"s{sid}.parquet", logger=logger,
            )

        if manure_mass_ledger:
            manure_dir = outputs_dir / "afo_mass_ledger"
            manure_dir.mkdir(parents=True, exist_ok=True)
            manure_df = pd.DataFrame([dict(scenario=sid, **rec) for rec in manure_mass_ledger])
            _write_parquet_atomic(manure_df, manure_dir / f"s{sid}.parquet", logger=logger)
            budget_rows = build_operation_budget_rows(ctx, sid, manure_df, response_state=response_state)
            budgets_dir = outputs_dir / "afo_operation_budgets"
            budgets_dir.mkdir(parents=True, exist_ok=True)
            _write_parquet_atomic(pd.DataFrame(budget_rows), budgets_dir / f"s{sid}.parquet", logger=logger)
            effects = response_state.afo.effect_records
            if effects:
                effects_dir = outputs_dir / "afo_manure_bmp_effects"
                effects_dir.mkdir(parents=True, exist_ok=True)
                _write_parquet_atomic(pd.DataFrame([dict(scenario=sid, **rec) for rec in effects]),
                                      effects_dir / f"s{sid}.parquet", logger=logger)

        # Direct feedlot and manure-field components retained independently
        # through BMP application (kg/year) to enable source-specific auditing.
        if afo_assignments:
            component_rows = build_load_component_rows(ctx, sid, response_state=response_state)
            component_dir = outputs_dir / "afo_load_components"
            component_dir.mkdir(parents=True, exist_ok=True)
            _write_parquet_atomic(pd.DataFrame(component_rows), component_dir / f"s{sid}.parquet", logger=logger)

        # Copy completed scientific values for stable parcel output records.
        load_rates = scientific_model.load_rates.copy()
        # Parcel-level before/after
        for parcel_idx, pid_i in enumerate(ctx.parcel_ids):
            row = dict(scenario=sid, pid=str(pid_i))
            for pol_idx, pol in enumerate(ctx.pollutants):
                # Explicit areal-load-rate columns are canonical.
                row[f"baseline_load_rate_{pol}_kg_ha_yr"] = float(baseline_load_rates[parcel_idx, pol_idx])
                row[f"final_load_rate_{pol}_kg_ha_yr"] = float(load_rates[parcel_idx, pol_idx])
            scenario_parcels.append(row)

        # The scientific model owns derived load diagnostics; the driver
        # merely collects and persists the model-supplied records.
        scenario_load_parameters = build_parameter_diagnostics(
            ctx, sid, load_state, process_methods=run.model.method_plan.process_methods,
        )

        # Build summary tables once, then write parquet outputs.
        summary_df = collector.generate_summary_dataframe()
        rollup = collector.generate_rollup_summary()
        summary_with_rollup = pd.concat([summary_df, pd.DataFrame([rollup])], ignore_index=True)

        # Write per-scenario parquet tables.
        bmps_dir = outputs_dir / "bmps"
        parcels_dir = outputs_dir / "parcels"
        load_parameters_dir = outputs_dir / "load_parameters"
        metrics_dir = outputs_dir / DIR_SCENARIO_METRICS
        output_dirs = [bmps_dir, parcels_dir, metrics_dir]
        if scenario_load_parameters:
            output_dirs.append(load_parameters_dir)
        for d in output_dirs:
            d.mkdir(parents=True, exist_ok=True)

        bmps_parquet = bmps_dir / f"s{sid}.parquet"
        parcels_parquet = parcels_dir / f"s{sid}.parquet"
        metrics_parquet = metrics_dir / f"s{sid}.parquet"
        _write_parquet_atomic(pd.DataFrame(scenario_bmps), bmps_parquet, logger=logger)
        _write_parquet_atomic(pd.DataFrame(scenario_parcels), parcels_parquet, logger=logger)
        _write_parquet_atomic(summary_with_rollup, metrics_parquet, logger=logger)
        if scenario_load_parameters:
            load_parameters_parquet = load_parameters_dir / f"s{sid}.parquet"
            _write_parquet_atomic(pd.DataFrame(scenario_load_parameters), load_parameters_parquet, logger=logger)

        logger.info(f"Wrote per-scenario BMPs parquet: {bmps_parquet}")
        logger.info(f"Wrote per-scenario parcels parquet: {parcels_parquet}")
        if scenario_load_parameters:
            logger.info(f"Wrote realized PLET/RUSLE parameters parquet: {load_parameters_parquet}")
        logger.info(f"Wrote canonical scenario metrics parquet: {metrics_parquet}")
        logger.info(f"=== scenario {sid} end (cost={total_cost:.2f}, bmp={total_bmp}) ===")
    return records
