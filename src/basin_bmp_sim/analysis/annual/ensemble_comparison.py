"""Compare saved annual ensemble results without rerunning science.

Pareto frontiers are descriptive two-objective summaries of *strategy means*,
not policy optimization, statistical significance tests or proof of scientific
interchangeability. Independently generated ensembles are never treated as
paired observations, even if their seeds coincide.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
from typing import Any

import numpy as np

from basin_bmp_sim.common.paths import replace_with_windows_retry
from basin_bmp_sim.analysis.annual.ensemble_analysis import DecisionSupportConfig
from basin_bmp_sim.outputs.annual_ensemble import validate_annual_ensemble
from basin_bmp_sim.analysis.annual.ensemble_analysis import analyze_ensemble
from basin_bmp_sim.common.json_io import write_json_atomic

COMPARISON_CONFIG_SCHEMA_VERSION = 1
COMPARISON_RESULT_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class StrategySource:
    name: str
    ensemble_result: Path


@dataclass(frozen=True)
class StrategyComparisonConfig:
    strategies: tuple[StrategySource, ...]
    primary_target: str | None = None
    comparison_mode: str = "descriptive"
    scientific_comparability_confirmed: bool = False
    scientific_model_id: str | None = None

    @classmethod
    def read(cls, filename: str | Path) -> "StrategyComparisonConfig":
        """Read and validate the ensemble comparison configuration.

        Parameters
        ----------
        filename : str | Path
            Named-strategy comparison configuration JSON to read.

        Returns
        -------
        StrategyComparisonConfig
            Validated configuration with normalized scientific and execution
            settings.
        """
        source = Path(filename).expanduser().resolve(strict=True)
        try:
            data = json.loads(source.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid strategy comparison JSON") from exc
        known = {"schema_version", "strategies", "primary_target", "comparison_mode",
                 "scientific_comparability_confirmed", "scientific_model_id"}
        if (not isinstance(data, dict) or set(data) - known or
                type(data.get("schema_version")) is not int or
                data["schema_version"] != COMPARISON_CONFIG_SCHEMA_VERSION):
            raise ValueError("Unsupported strategy comparison schema or unknown fields")
        incoming = data.get("strategies")
        if not isinstance(incoming, list) or len(incoming) < 2:
            raise ValueError("Comparison requires at least two strategies")
        strategies, names, paths = [], set(), set()
        for i, item in enumerate(incoming):
            if not isinstance(item, dict) or set(item) != {"name", "ensemble_result"}:
                raise ValueError(f"Strategy {i} must have name and ensemble_result only")
            name, filename = item["name"], item["ensemble_result"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Strategy {i} name must be nonempty")
            if not isinstance(filename, str) or not filename.strip():
                raise ValueError(f"Strategy {i} ensemble_result must be a file path")
            if name in names:
                raise ValueError(f"Duplicate strategy name: {name}")
            path = (source.parent / filename).resolve(strict=True)
            if not path.is_file():
                raise ValueError(f"Strategy {i} ensemble_result must be a file")
            if path in paths:
                raise ValueError("Each strategy must have a distinct ensemble result file")
            names.add(name)
            paths.add(path)
            strategies.append(StrategySource(name, path))
        mode = data.get("comparison_mode", "descriptive")
        if mode not in ("descriptive", "comparable") or not isinstance(mode, str):
            raise ValueError("comparison_mode must be descriptive or comparable")
        asserted = data.get("scientific_comparability_confirmed", False)
        if type(asserted) is not bool:
            raise ValueError("scientific_comparability_confirmed must be boolean")
        model_id = data.get("scientific_model_id")
        if model_id is not None and (not isinstance(model_id, str) or not model_id.strip()):
            raise ValueError("scientific_model_id must be nonempty when supplied")
        if mode == "comparable" and (not asserted or model_id is None):
            raise ValueError("Comparable frontiers require confirmed scientific comparability and scientific_model_id")
        if mode == "descriptive" and asserted:
            raise ValueError("Comparability confirmation is only valid in comparable mode")
        primary = data.get("primary_target")
        if primary is not None and (not isinstance(primary, str) or not primary.strip()):
            raise ValueError("primary_target must be a nonempty target name")
        return cls(tuple(strategies), primary, mode, asserted, model_id)


def _pareto_flags(costs: list[float], benefits: list[float]) -> list[bool]:
    """Minimize mean cost and maximize benefit; ties do not dominate.

    Parameters
    ----------
    costs : list[float]
        Mean implementation costs in USD for the compared strategies.
    benefits : list[float]
        Mean environmental benefits in the declared response units.

    Returns
    -------
    list of bool
        Nondominance flags for minimized costs and maximized benefits.
    """
    from basin_bmp_sim.analysis.pareto import pareto_flags
    if len(costs) != len(benefits):
        raise ValueError("Cost and benefit counts differ")
    return pareto_flags(zip(costs, (-b for b in benefits))) if costs else []


def _load_and_compare(config: StrategyComparisonConfig,
                      target_config: DecisionSupportConfig) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Validate complete source files and calculate descriptive comparisons.

    Parameters
    ----------
    config : StrategyComparisonConfig
        Named ensemble sources, primary target and declared scientific
        comparability.
    target_config : DecisionSupportConfig
        Validated annual pollutant/outlet removal targets and optional
        budget in USD.

    Returns
    -------
    tuple of dict and list of dict
        Comparison report and validated per-strategy records retaining
        realization arrays for subsequent analyses.
    """
    if config.primary_target is not None and config.primary_target not in {t.name for t in target_config.targets}:
        raise ValueError("primary_target must match a target name from decision-support config")
    primary = config.primary_target or target_config.targets[0].name
    records: list[dict[str, Any]] = []
    for spec in config.strategies:
        data_bytes = spec.ensemble_result.read_bytes()
        try:
            ensemble = json.loads(data_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid ensemble JSON for strategy {spec.name!r}") from exc
        manifest, costs, removals = validate_annual_ensemble(ensemble)
        analysis = analyze_ensemble(ensemble, target_config, source_sha256=sha256(data_bytes).hexdigest())
        target_values = {}
        for target, analysis_row in zip(target_config.targets, analysis["targets"]):
            col = (manifest["pollutants"].index(target.pollutant) * len(manifest["outlet_oids"])
                   + manifest["outlet_oids"].index(target.outlet_oid))
            target_values[target.name] = removals[:, col].copy()
        records.append({"spec": spec, "manifest": manifest, "backend": ensemble["backend"],
                        "analysis": analysis, "costs": costs, "target_values": target_values,
                        # Phase 16 uses these validated identities to distinguish
                        # independently seeded runs from explicitly paired designs.
                        "scenario_ids": tuple(r["scenario_id"] for r in ensemble["scenario_summaries"]),
                        "worker_seeds": tuple(r["worker_seed"] for r in ensemble["scenario_summaries"])})

    base = records[0]
    pollutant_outlets = (base["manifest"]["pollutants"], base["manifest"]["outlet_oids"])
    for record in records[1:]:
        ids = (record["manifest"]["pollutants"], record["manifest"]["outlet_oids"])
        if ids != pollutant_outlets:
            raise ValueError("Cannot compare different pollutant or outlet identities/order")
    if config.comparison_mode == "comparable":
        for record in records[1:]:
            if record["backend"] != base["backend"] or record["manifest"] != base["manifest"]:
                raise ValueError("Comparable Pareto results require identical backend and full index manifest")

    strategy_rows = []
    for record in records:
        analysis = record["analysis"]
        strategy_rows.append({
            "name": record["spec"].name,
            "ensemble_result": str(record["spec"].ensemble_result),
            "source_sha256": analysis["source_ensemble_sha256"],
            "backend": record["backend"],
            "base_seed": analysis["base_seed"],
            "n_scenarios": analysis["n_scenarios"],
            "mean_implementation_cost_usd": float(np.mean(record["costs"])),
            "implementation_cost_usd": analysis["implementation_cost_usd"],
            "within_budget": analysis["within_budget"],
            "joint_all_targets": analysis["joint_all_targets"],
            "targets": [{
                "name": row["name"], "pollutant": row["pollutant"],
                "outlet_oid": row["outlet_oid"],
                "minimum_removed_mass_kg": row["minimum_removed_mass_kg"],
                "attainment": row["attainment"],
                "signed_removed_mass_kg": row["signed_removed_mass_kg"],
                "cost_effectiveness": row["cost_effectiveness"],
                **({"attainment_within_budget": row["attainment_within_budget"],
                    "conditional_attainment_given_within_budget": row["conditional_attainment_given_within_budget"]}
                   if "attainment_within_budget" in row else {}),
            } for row in analysis["targets"]],
        })
    costs = [row["mean_implementation_cost_usd"] for row in strategy_rows]
    fronts = {}
    if config.comparison_mode == "comparable":
        for target in target_config.targets:
            t_idx = next(i for i, t in enumerate(target_config.targets) if t.name == target.name)
            masses = [row["targets"][t_idx]["signed_removed_mass_kg"]["mean"] for row in strategy_rows]
            probabilities = [row["targets"][t_idx]["attainment"]["probability"] for row in strategy_rows]
            fronts[target.name] = {
                "mean_cost_vs_mean_annual_kg": dict(zip(
                    [s.name for s in config.strategies], _pareto_flags(costs, masses))),
                "mean_cost_vs_attainment_probability": dict(zip(
                    [s.name for s in config.strategies], _pareto_flags(costs, probabilities))),
            }
    return {
        "comparison_schema_version": COMPARISON_RESULT_SCHEMA_VERSION,
        "comparison_mode": config.comparison_mode,
        "scientific_comparability_confirmed": config.scientific_comparability_confirmed,
        "scientific_model_id": config.scientific_model_id,
        "primary_target": primary,
        "targets": [vars(target) for target in target_config.targets],
        "budget_usd": target_config.budget_usd,
        "pollutants": pollutant_outlets[0], "outlet_oids": pollutant_outlets[1],
        "strategies": strategy_rows, "pareto_frontiers": fronts if fronts else None,
        "interpretation": {
            "quantities": "Signed annual outlet mass removed (kg), and implementation costs (USD); not ambient concentrations or lifecycle costs.",
            "comparison": "Unpaired descriptive statistics conditional on each ensemble and its scientific backend; shared seeds do not imply paired outcomes.",
            "pareto": "Non-dominated STRATEGY MEANS only (minimize mean cost; maximize mean removal or attainment probability); no inference about individual realization dominance, statistical significance, or optimality.",
            "comparability": "Matching pollutant/outlet labels are not proof of matching geography, forcing, loading definitions, uncertainty or model validity. Comparable mode requires an explicit analyst assertion plus equal backend and full index manifest; it does not verify scientific equivalence.",
        },
    }, records


def _atomic_text(path: Path, value: str) -> None:
    """Atomically publish UTF-8 text beside its destination.

    Parameters
    ----------
    path : Path
        Final report or SVG destination; replacement is atomic for this
        file.
    value : str
        Complete UTF-8 report or SVG contents to publish.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f'.{path.name}.', suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            file.write(value)
            file.flush()
            os.fsync(file.fileno())
        replace_with_windows_retry(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_strategy_comparison(comparison_config: str | Path, target_config: str | Path,
                              destination: str | Path, *, charts_dir: str | Path | None = None) -> Path:
    """Read and validate all sources before publishing a deterministic report/charts.

    This is post-processing: it NEVER modifies an ensemble, replay or checkpoint.
    Destinations are written atomically per file, not as a multi-file transaction.

    Parameters
    ----------
    comparison_config : str | Path
        JSON path for the named strategy sources and scientific-
        comparability declarations.
    target_config : str | Path
        JSON path for annual pollutant/outlet removal targets and optional
        budget.
    destination : str | Path
        Destination path at which the completed artifact is published.
    charts_dir : str | Path | None
        Optional directory in which deterministic comparison SVGs are
        published.

    Returns
    -------
    pathlib.Path
        Published comparison report path.
    """
    config_path = Path(comparison_config).expanduser().resolve(strict=True)
    target_path = Path(target_config).expanduser().resolve(strict=True)
    dest = Path(destination).expanduser().resolve()
    config = StrategyComparisonConfig.read(config_path)
    targets = DecisionSupportConfig.read(target_path)
    forbidden = {config_path, target_path, *(s.ensemble_result for s in config.strategies)}
    figures = [] if charts_dir is None else [
        (Path(charts_dir).expanduser().resolve() / "cost_vs_reduction.svg"),
        (Path(charts_dir).expanduser().resolve() / "attainment_curves.svg"),
    ]
    if dest in forbidden or any(p in forbidden or p == dest for p in figures):
        raise ValueError("Comparison destinations must not overwrite source or configuration files")
    report, records = _load_and_compare(config, targets)
    graphics = []
    if figures:
        from basin_bmp_sim.analysis.reporting.annual_comparison_figures import (
            render_cost_removal_svg, render_attainment_curve_svg,
        )
        graphics = [render_cost_removal_svg(report), render_attainment_curve_svg(report, records)]
    write_json_atomic(dest, report)
    for figure, contents in zip(figures, graphics):
        _atomic_text(figure, contents)
    return dest


def main() -> None:
    """Compare completed annual ensembles from command-line arguments."""
    import argparse
    parser = argparse.ArgumentParser(description="Compare completed annual strategy ensembles")
    parser.add_argument("comparison_config", type=Path)
    parser.add_argument("decision_support_config", type=Path)
    parser.add_argument("comparison_result", type=Path)
    parser.add_argument("--charts-dir", type=Path, default=None,
                        help="Optionally write cost_vs_reduction.svg and attainment_curves.svg")
    args = parser.parse_args()
    print(write_strategy_comparison(args.comparison_config, args.decision_support_config,
                                    args.comparison_result, charts_dir=args.charts_dir))


if __name__ == "__main__":
    main()
