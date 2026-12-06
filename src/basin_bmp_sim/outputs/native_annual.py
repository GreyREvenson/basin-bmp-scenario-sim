"""Reserve and publish the persisted artifacts of a native annual simulation."""
from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd

from basin_bmp_sim.common import io
from basin_bmp_sim.common.json_io import write_json_atomic
from basin_bmp_sim.common.paths import _resolved, validate_output_paths
from basin_bmp_sim.common.provenance import _files_for_path, sqlite_companions
from basin_bmp_sim.config.annual.assets import scientific_input_references
from basin_bmp_sim.config.keys import CFG_OUTPUTS
from basin_bmp_sim.outputs.annual_records import DIR_SCENARIO_METRICS
from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord

if TYPE_CHECKING:
    from basin_bmp_sim.analysis.annual.bmp_summaries import BMPSummaryCollector
    from basin_bmp_sim.science.annual.realization import AnnualModelRealization


def _input_paths(cfg, base):
    paths = []
    for _, path in scientific_input_references(cfg, base):
        paths.append(path)
        # Protect SQLite companion names even if not present at preflight.
        paths.extend(sqlite_companions(path))
        # Protect shapefile sidecars too. Directory roots already protect
        # descendants, so do not recursively scan large data directories here.
        if path.is_file() and path.suffix.lower() == ".shp":
            paths.extend(_files_for_path(path))
    return paths


def validate_native_output(cfg, *, config_path=None, replay_dir=None, allow_driver_log=False) -> Path:
    """Require a new/empty output directory, separate from all known inputs."""
    directory = _resolved(cfg[CFG_OUTPUTS])
    base = _resolved(config_path).parent if config_path is not None else Path.cwd()
    validate_output_paths([directory], [config_path, replay_dir, Path(__file__).resolve().parents[1],
                                        *_input_paths(cfg, base)])
    if directory.exists():
        if not directory.is_dir():
            raise ValueError(f"Native output path must be a directory: {directory}")
        for entry in directory.iterdir():
            if (allow_driver_log and entry.name == "log.txt" and entry.is_file()
                    and not entry.is_symlink()):
                continue
            raise ValueError(f"Native output directory is not empty; choose a new directory: {directory}")
    return directory


NATIVE_RUN_MANIFEST = "run_manifest.json"


def reserve_native_output(cfg, *, n_scenarios: int, replay_dir=None) -> Path:
    """Claim the directory before workers write, including for direct annual runner calls.

    The driver logger may already have created log.txt. An exclusive manifest
    creation prevents a second driver from claiming the same directory.
    """
    directory = validate_native_output(cfg, replay_dir=replay_dir, allow_driver_log=True)
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / NATIVE_RUN_MANIFEST).open("x", encoding="utf-8") as stream:
        json.dump({"schema_version": 1, "status": "incomplete",
                   "requested_scenarios": n_scenarios}, stream, indent=2)
        stream.write("\n")
    return directory


def finish_native_output(directory: Path, *, requested: int, completed: int) -> None:
    """Publish the simulation file inventory after successful output collection."""
    files = sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*")
                   if p.is_file() and p != directory / NATIVE_RUN_MANIFEST)
    write_json_atomic(directory / NATIVE_RUN_MANIFEST, {
        "schema_version": 1, "status": "complete" if completed == requested else "partial",
        "requested_scenarios": requested, "completed_scenarios": completed, "files": files,
    })


def _parcel_load_table(sid, ctx, baseline_rates, final_rates):
    """Preserve the model's parcel and pollutant order in its before/after table."""
    rows = []
    for idx, pid in enumerate(ctx.parcel_ids):
        row = {"scenario": sid, "pid": str(pid)}
        for p, pollutant in enumerate(ctx.pollutants):
            row[f"baseline_load_rate_{pollutant}_kg_ha_yr"] = float(baseline_rates[idx, p])
            row[f"final_load_rate_{pollutant}_kg_ha_yr"] = float(final_rates[idx, p])
        rows.append(row)
    return pd.DataFrame(rows)


def write_annual_scenario(
    directory: Path,
    replay: AnnualReplayRecord,
    model: AnnualModelRealization,
    baseline_rates,
    bmp_records: list[dict],
    collector: BMPSummaryCollector,
    logger,
) -> None:
    """Serialize a completed realization's replay, diagnostics and summary tables."""
    from basin_bmp_sim.science.accounting.afo import build_load_component_rows, build_operation_budget_rows
    from basin_bmp_sim.science.formulations.plet_rusle.diagnostics import build_parameter_diagnostics

    sid = replay.scenario_id
    replay.save(directory / "scenario_definitions" / f"s{sid}.json")

    def write_table(name, table):
        path = directory / name / f"s{sid}.parquet"
        io._write_parquet_atomic(table, path, logger=logger)
        return path

    ctx = model.ctx
    if model.afo_assignments:
        write_table("afo_manure_assignments", pd.DataFrame([
            dict(scenario=sid, **row) for row in model.afo_assignments
        ]))
    if model.manure_mass_ledger:
        ledger = pd.DataFrame([dict(scenario=sid, **row) for row in model.manure_mass_ledger])
        write_table("afo_mass_ledger", ledger)
        budgets = build_operation_budget_rows(ctx, sid, ledger, response_state=model.response_state)
        write_table("afo_operation_budgets", pd.DataFrame(budgets))
        effects = model.response_state.afo.effect_records
        if effects:
            write_table("afo_manure_bmp_effects", pd.DataFrame([
                dict(scenario=sid, **row) for row in effects
            ]))
    if model.afo_assignments:
        components = build_load_component_rows(ctx, sid, response_state=model.response_state)
        write_table("afo_load_components", pd.DataFrame(components))

    parcels = _parcel_load_table(sid, ctx, baseline_rates, model.load_rates)
    parameters = build_parameter_diagnostics(
        ctx, sid, model.load_state, process_methods=model.method_plan.process_methods,
    )
    summary = collector.generate_summary_dataframe()
    rollup = collector.generate_rollup_summary()
    metrics = pd.concat([summary, pd.DataFrame([rollup])], ignore_index=True)
    bmp_path = write_table("bmps", pd.DataFrame(bmp_records))
    parcel_path = write_table("parcels", parcels)
    metrics_path = write_table(DIR_SCENARIO_METRICS, metrics)
    if parameters:
        parameter_path = write_table("load_parameters", pd.DataFrame(parameters))
    logger.info(f"Wrote per-scenario BMPs parquet: {bmp_path}")
    logger.info(f"Wrote per-scenario parcels parquet: {parcel_path}")
    if parameters:
        logger.info(f"Wrote realized PLET/RUSLE parameters parquet: {parameter_path}")
    logger.info(f"Wrote canonical scenario metrics parquet: {metrics_path}")
