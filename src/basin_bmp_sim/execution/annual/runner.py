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

from joblib import Parallel, delayed
from numpy.random import SeedSequence

from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord
from basin_bmp_sim.outputs.native_annual import finish_native_output, reserve_native_output, write_annual_scenario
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
from basin_bmp_sim.config.keys import CFG_BMP_COST, CFG_PARALLEL, CFG_VERBOSE
from basin_bmp_sim.domain.annual_input_keys import DATA_N_SCENARIOS, DATA_RANDOM_SEED


@dataclass(frozen=True)
class NativeAnnualInputs:
    """Prepared science and placement inputs shared by native workers."""

    science: PreparedAnnualInputs
    placement: PreparedPlacementInputs


class AnnualEnsembleRunner:
    """Schedule annual realizations using separately prepared native inputs."""

    def __init__(self, cfg, data, logger):
        """Prepare scientific and placement inputs shared by native annual workers.

        Parameters
        ----------
        cfg : mapping
            Resolved native annual model and placement configuration.
        data : dict
            Loaded native input tables and run settings, including scenario count
            and random seed.
        logger : logging.Logger
            Logger receiving diagnostic and progress messages.
        """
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

        Parameters
        ----------
        replay_dir : str or pathlib.Path or None, optional
            Directory containing one completed annual replay file per requested
            scenario; None generates new realizations.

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
        outputs_dir = reserve_native_output(self.cfg, n_scenarios=n_scenarios, replay_dir=replay_dir)
        self.logger.info(f"Running {n_scenarios} scenario(s) with n_jobs={n_jobs}")
        func = delayed(_run_one_scenario)
        results = Parallel(n_jobs=n_jobs)(
            func(self.prepared, self.cfg, sidx, int(child_seeds[sidx].generate_state(1)[0]),
                 outputs_dir, replay_scenarios[sidx])
            for sidx in range(n_scenarios)
        )

        trajectories = collect_and_write_trajectories(results, outputs_dir, self.logger)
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
    scenario_definition : AnnualReplayRecord or None, optional
        Recorded realization to replay, or None to sample a new one using the
        worker seed.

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
        baseline_load_rates = run.model.baseline_load_rates.copy()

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

        write_annual_scenario(
            outputs_dir, run.completed_replay(), run.model, baseline_load_rates, scenario_bmps, collector, logger,
        )
        logger.info(f"=== scenario {sid} end (cost={total_cost:.2f}, bmp={total_bmp}) ===")
    return records
