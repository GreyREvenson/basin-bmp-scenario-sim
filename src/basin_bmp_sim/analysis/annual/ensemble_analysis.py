"""Decision support for saved annual ensemble results.

The input is an *existing* Phase 12/13 result-schema-v2 ensemble JSON, not
native Parquet output. This module never initializes a model or draws RNG.
Targets refer to signed **annual outlet mass removed** (kg), not outlet
concentration or compliance with an absolute ambient water-quality standard.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from basin_bmp_sim.outputs.annual_ensemble import (
    ENSEMBLE_RESULT_SCHEMA_VERSION, finite_annual_number, validate_annual_ensemble,
)
from basin_bmp_sim.analysis.annual.ensemble_statistics import population_statistics

ANALYSIS_CONFIG_SCHEMA_VERSION = 1
ANALYSIS_RESULT_SCHEMA_VERSION = 1
_WILSON_Z_95 = 1.959963984540054




@dataclass(frozen=True)
class ReductionTarget:
    """A target for a single named pollutant and outlet, in annual kg removed."""

    name: str
    pollutant: str
    outlet_oid: str
    minimum_removed_mass_kg: float


@dataclass(frozen=True)
class DecisionSupportConfig:
    targets: tuple[ReductionTarget, ...]
    budget_usd: float | None = None

    @classmethod
    def read(cls, filename: str | Path) -> "DecisionSupportConfig":
        """Read and validate the ensemble analysis configuration.

        Parameters
        ----------
        filename : str | Path
            Annual decision-support configuration JSON to read.

        Returns
        -------
        DecisionSupportConfig
            Validated configuration with normalized scientific and execution
            settings.
        """
        path = Path(filename).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("Decision-support configuration must be a JSON file")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Invalid decision-support JSON") from exc
        if (not isinstance(raw, dict) or set(raw) - {"schema_version", "targets", "budget_usd"}
                or raw.get("schema_version") != ANALYSIS_CONFIG_SCHEMA_VERSION
                or type(raw.get("schema_version")) is not int):
            raise ValueError("Decision-support configuration has unknown fields or schema version")
        incoming = raw.get("targets")
        if not isinstance(incoming, list) or not incoming:
            raise ValueError("Decision-support targets must be a nonempty list")
        targets = []
        names = set()
        for index, item in enumerate(incoming):
            if (not isinstance(item, dict) or
                    set(item) != {"name", "pollutant", "outlet_oid", "minimum_removed_mass_kg"}):
                raise ValueError(f"Target {index} must contain exactly the defined target fields")
            for key in ("name", "pollutant", "outlet_oid"):
                if not isinstance(item[key], str) or not item[key].strip():
                    raise ValueError(f"Target {index} {key} must be a nonempty string")
            if item["name"] in names:
                raise ValueError(f"Duplicate decision-support target name: {item['name']}")
            names.add(item["name"])
            targets.append(ReductionTarget(
                name=item["name"], pollutant=item["pollutant"],
                outlet_oid=item["outlet_oid"],
                minimum_removed_mass_kg=finite_annual_number(
                    item["minimum_removed_mass_kg"],
                    field=f"Target {index} minimum_removed_mass_kg", minimum=0.0),
            ))
        budget = (None if "budget_usd" not in raw else
                  finite_annual_number(raw["budget_usd"], field="budget_usd", minimum=0.0))
        return cls(tuple(targets), budget)


def _event(event: np.ndarray) -> dict[str, Any]:
    """Empirical probability and a Wilson interval for Monte Carlo sampling error.

    This interval assumes independent Monte Carlo realizations; it does not
    characterize structural or observation uncertainty in a watershed model.

    Parameters
    ----------
    event : np.ndarray
        One-dimensional Boolean indicators of the event across Monte Carlo
        realizations.

    Returns
    -------
    dict
        Event count and empirical fraction with a 95% Wilson interval for
        Monte Carlo precision.
    """
    n = len(event)
    count = int(np.count_nonzero(event))
    p = count / n
    z2 = _WILSON_Z_95**2
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    radius = (_WILSON_Z_95 / denom) * math.sqrt(p * (1 - p) / n + z2 / (4 * n**2))
    return {
        "count": count,
        "n_scenarios": n,
        "probability": p,
        "wilson_95_mc_interval": [max(0.0, center - radius), min(1.0, center + radius)],
    }




def analyze_ensemble(ensemble: Mapping[str, Any], config: DecisionSupportConfig,
                     *, source_sha256: str) -> dict[str, Any]:
    """Summarize annual mass-reduction targets without modifying ensemble data.

    The ratio USD / (kg removed per modeled annual realization) is a *proxy*,
    not lifecycle or present-value cost-effectiveness. Nonpositive signed
    removals have undefined ratios; they are reported, never dropped from
    attainment probabilities.

    Parameters
    ----------
    ensemble : Mapping[str, Any]
        Validated historical annual result ensemble with aligned realization
        IDs, metrics and provenance.
    config : DecisionSupportConfig
        Named annual pollutant/outlet removal thresholds and optional
        implementation budget.
    source_sha256 : str
        SHA-256 digest of the corresponding verified source artifact.

    Returns
    -------
    dict
        Annual cost and signed-removal statistics, target-event fractions
        and Monte Carlo intervals, with provenance.
    """
    if not isinstance(config, DecisionSupportConfig) or not config.targets:
        raise ValueError("Expected nonempty DecisionSupportConfig")
    manifest, costs, removals = validate_annual_ensemble(ensemble)
    pollutants, outlets = manifest["pollutants"], manifest["outlet_oids"]
    count = len(costs)
    budget_event = None if config.budget_usd is None else costs <= config.budget_usd
    all_met = np.ones(count, dtype=np.bool_)
    target_rows = []
    for target in config.targets:
        if target.pollutant not in pollutants or target.outlet_oid not in outlets:
            raise ValueError(f"Unknown pollutant or outlet identity for target {target.name!r}")
        column = pollutants.index(target.pollutant) * len(outlets) + outlets.index(target.outlet_oid)
        amounts = removals[:, column]
        met = amounts >= target.minimum_removed_mass_kg
        all_met &= met
        positive = amounts > 0.0
        ratios = np.divide(costs[positive], amounts[positive])
        item = {
            "name": target.name,
            "pollutant": target.pollutant,
            "outlet_oid": target.outlet_oid,
            "minimum_removed_mass_kg": target.minimum_removed_mass_kg,
            "attainment": _event(met),
            "signed_removed_mass_kg": population_statistics(amounts),
            "cost_effectiveness": {
                "units": "USD / (kg removed in modeled annual realization)",
                "positive_reduction_scenarios": int(np.count_nonzero(positive)),
                "undefined_zero_or_negative_reduction_scenarios": int(np.count_nonzero(~positive)),
                "usd_per_kg_annual_removed": population_statistics(ratios) if ratios.size else None,
            },
        }
        if budget_event is not None:
            item["attainment_within_budget"] = _event(met & budget_event)
            within = int(np.count_nonzero(budget_event))
            item["conditional_attainment_given_within_budget"] = (
                int(np.count_nonzero(met & budget_event)) / within if within else None)
        target_rows.append(item)
    joint = _event(all_met)
    if budget_event is not None:
        joint = {**joint, "all_targets_within_budget": _event(all_met & budget_event)}
    return {
        "analysis_schema_version": ANALYSIS_RESULT_SCHEMA_VERSION,
        "source_ensemble_sha256": source_sha256,
        "ensemble_result_schema_version": ENSEMBLE_RESULT_SCHEMA_VERSION,
        "backend": ensemble["backend"],
        "base_seed": ensemble["base_seed"],
        "first_scenario_id": ensemble["first_scenario_id"],
        "n_scenarios": count,
        "index_manifest": manifest,
        "implementation_cost_usd": population_statistics(costs),
        "budget_usd": config.budget_usd,
        "within_budget": _event(budget_event) if budget_event is not None else None,
        "targets": target_rows,
        "joint_all_targets": joint,
        "interpretation": {
            "attainment": "Empirical fraction of independent annual Monte Carlo scenarios whose signed outlet removal is at least the specified kg target, inclusive of equality.",
            "uncertainty": "Wilson 95% intervals represent finite-sample Monte Carlo precision under independent scenarios, not scientific-model uncertainty or regulatory confidence.",
            "cost": "Implementation USD divided by modeled annual kg removed; not a discounted/lifetime cost effectiveness estimate.",
            "limitations": "No outlet baseline load or concentration is supplied; absolute concentration/standard attainment cannot be inferred. Different scientific backends are not assumed equivalent.",
        },
    }


def write_ensemble_analysis(ensemble_file: str | Path, config_file: str | Path,
                            destination: str | Path) -> Path:
    """Analyze a completed ensemble and atomically publish a separate JSON.

    The original ensemble and checkpoint files are read-only. Validation is
    completed before touching the destination; on failure an earlier report
    remains intact. The Phase 12/13 JSON is parsed in memory.

    Parameters
    ----------
    ensemble_file : str | Path
        Path to a completed historical annual ensemble JSON file.
    config_file : str | Path
        Path to the analysis configuration JSON file.
    destination : str | Path
        Destination path at which the completed artifact is published.

    Returns
    -------
    pathlib.Path
        Published annual decision-analysis JSON path.
    """
    source = Path(ensemble_file).expanduser().resolve(strict=True)
    dest = Path(destination).expanduser().resolve()
    if source == dest:
        raise ValueError("Analysis destination must differ from ensemble source")
    if Path(config_file).expanduser().resolve() == dest:
        raise ValueError("Analysis destination must differ from analysis configuration")
    config = DecisionSupportConfig.read(config_file)
    content = source.read_bytes()
    try:
        result = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid ensemble result JSON") from exc
    report = analyze_ensemble(result, config, source_sha256=sha256(content).hexdigest())
    from basin_bmp_sim.common.json_io import write_json_atomic
    write_json_atomic(dest, report)
    return dest


def main() -> None:
    """Analyze a completed annual ensemble from command-line arguments."""
    import argparse
    parser = argparse.ArgumentParser(description="Analyze a completed annual ensemble result-v2 file")
    parser.add_argument("ensemble_result", type=Path)
    parser.add_argument("analysis_config", type=Path)
    parser.add_argument("analysis_result", type=Path)
    args = parser.parse_args()
    print(write_ensemble_analysis(args.ensemble_result, args.analysis_config, args.analysis_result))


if __name__ == "__main__":
    main()
