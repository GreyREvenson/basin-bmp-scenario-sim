"""Run the optional native annual workflow from a YAML settings file."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from basin_bmp_sim.config.keys import (
    CFG_BMP_LIMIT_N,
    CFG_N_SCENARIOS,
    CFG_OUTPUTS,
    CFG_PARALLEL,
    CFG_RANDOM_SEED,
    CFG_VERBOSE,
)
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.inputs import load_and_validate_all
from basin_bmp_sim.config.annual.settings import normalize_config, resolve_config_paths, validate_config
from basin_bmp_sim.common.logging import make_logger
from basin_bmp_sim.execution.annual.runner import AnnualEnsembleRunner
from basin_bmp_sim.analysis.reporting.annual_trajectory_figures import make_summary_plots


def parse_args(argv=None) -> argparse.Namespace:
    """Read command-line options for this script.

    Parameters
    ----------
    argv : sequence of str or None, optional
        Command-line arguments; None uses the process command line.

    Returns
    -------
    argparse.Namespace
        Parsed command-line arguments.
    """
    parser = argparse.ArgumentParser(
        description="Run the native annual BMP workflow using a YAML configuration file. "
                    "For general studies use basin-bmp-run and basin-bmp-report."
    )
    parser.add_argument("config", nargs="?", help="Path to the YAML configuration file (native mode)")
    # Recognize retired options only to give an actionable migration error;
    # none selects or imports the former execution infrastructure.
    retired = ("backend-selection", "coupled-result", "analysis-config",
               "analysis-result", "input-trace-result", "input-ledger-result")
    for option in retired:
        parser.add_argument("--" + option, help=argparse.SUPPRESS)
    parser.add_argument("--confirm-external-independent-draws", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--outputs", help="Override the outputs directory from config")
    parser.add_argument("--seed", type=int, help="Override random seed from config")
    parser.add_argument("--quiet", action="store_true", help="Disable console logging")
    parser.add_argument(
        "--scenario-replay-dir", type=Path,
        help="Replay recorded BMP realizations from a scenario_definitions directory; "
             "requires the same validated inputs, formulation, and seed",
    )
    parser.add_argument("--version", action="version", version="basin-bmp-sim 0.1.0")
    args = parser.parse_args(argv)
    if (any(getattr(args, option.replace("-", "_")) is not None for option in retired)
            or args.confirm_external_independent_draws):
        parser.error("The former selected-backend execution options have been retired. "
                     "Use basin-bmp-run with a study and an inventory evaluator factory, "
                     "then basin-bmp-report. Existing annual result files remain readable "
                     "by the annual analysis commands.")
    if args.config is None:
        parser.error("Supply a native YAML config; use basin-bmp-run for a general study")
    return args


def run_from_config(
    config_path: str | Path,
    *,
    outputs: str | Path | None = None,
    seed: int | None = None,
    n_scenarios: int | None = None,
    n_jobs: int | None = None,
    bmp_limit_n: int | None = None,
    verbose: bool | None = None,
    console: bool = True,
    make_plots: bool = True,
    scenario_replay_dir: str | Path | None = None,
) -> Path:
    """Run the model from one configuration file.

    Relative filesystem paths in the YAML are resolved against the YAML file's
    own directory before any inputs are loaded or parallel workers are started.
    Programmatic overrides are applied after path resolution.

    Parameters
    ----------
    config_path : str or pathlib.Path
        Path to the workflow YAML configuration.
    seed : int or None, optional
        Base random seed override from which native worker seeds are derived;
        None retains the configuration setting.
    n_scenarios : int or None, optional
        Number of annual realizations to execute, or None to retain the
        configuration setting.
    outputs : str or pathlib.Path or None, optional
        Output-directory override resolved against the current working
        directory; None retains the configuration setting.
    n_jobs : int or None, optional
        Joblib worker-count override; None retains the configured parallelism.
    bmp_limit_n : int or None, optional
        Maximum BMP placements per realization; None retains the configured
        count limit.
    verbose : bool or None, optional
        File logging verbosity override; None retains the configuration setting.
    console : bool, optional
        Whether progress and diagnostics are also emitted to the console.
    make_plots : bool, optional
        Whether to render summary figures after completing the annual
        simulation.
    scenario_replay_dir : str or pathlib.Path or None, optional
        Directory of completed scenario replay records; None generates new
        realizations.

    Returns
    -------
    pathlib.Path
        Native output directory containing completed scenario tables, replay
        records, trajectory data and any requested plots.
    """
    cfg_path = Path(config_path)
    cfg = normalize_config(read_config(cfg_path))
    resolve_config_paths(cfg, cfg_path)

    if outputs is not None:
        cfg[CFG_OUTPUTS] = str(Path(outputs).expanduser().resolve())
    if seed is not None:
        cfg[CFG_RANDOM_SEED] = int(seed)
    if n_scenarios is not None:
        cfg[CFG_N_SCENARIOS] = int(n_scenarios)
    if bmp_limit_n is not None:
        cfg[CFG_BMP_LIMIT_N] = int(bmp_limit_n)
    if n_jobs is not None:
        parallel = dict(cfg.get(CFG_PARALLEL) or {})
        parallel["n_jobs"] = int(n_jobs)
        cfg[CFG_PARALLEL] = parallel
    if verbose is not None:
        cfg[CFG_VERBOSE] = bool(verbose)

    validate_config(cfg)

    from basin_bmp_sim.outputs.native_annual import validate_native_output
    outputs_dir = validate_native_output(cfg, config_path=cfg_path, replay_dir=scenario_replay_dir)
    outputs_dir.mkdir(parents=True, exist_ok=True)

    file_verbose = bool(cfg[CFG_VERBOSE])
    logger, log_path = make_logger(outputs_dir, verbose=file_verbose, console=console)
    logger.info("Starting model run")
    logger.info(f"Config: {cfg_path}")
    logger.info(f"Logging to: {log_path}")

    # All configured input paths are absolute and all input datasets are loaded
    # before AnnualEnsembleRunner launches any parallel workers.
    data = load_and_validate_all(cfg, logger)

    sim = AnnualEnsembleRunner(cfg, data, logger)
    if scenario_replay_dir is None:
        scenario_records = sim.run_all_scenarios()
    else:
        scenario_records = sim.run_all_scenarios(replay_dir=scenario_replay_dir)

    if make_plots:
        make_summary_plots(cfg, data, scenario_records, outputs_dir, logger)

    logger.info("Model run complete")
    return outputs_dir


def main() -> None:
    """Parse CLI arguments and run the configured model."""
    args = parse_args()
    try:
        run_from_config(
            args.config,
            outputs=args.outputs,
            seed=args.seed,
            console=not args.quiet,
            scenario_replay_dir=args.scenario_replay_dir,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
