"""Read and validate the supported historical annual ensemble result format.

The producing integration has retired. Completed results remain analyzable;
their recorded seed policy and signed annual-mass meaning are unchanged.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
from typing import Any, Mapping
import numpy as np

ENSEMBLE_RESULT_SCHEMA_VERSION = 2


ENSEMBLE_SEED_POLICY = "numpy-seedsequence-spawn-uint64-v1"


def ensemble_worker_seeds(base_seed: int, n_scenarios: int) -> tuple[int, ...]:
    """Derive reproducible independent integer seeds, not native CLI seeds.

    The native Monte Carlo driver uses uint32 child state; the historical annual
    ensemble uses uint64 states. Seed equivalence to the native CLI is *not*
    asserted, even if both are given the same seed and science backend.

    Parameters
    ----------
    base_seed : int
        Unsigned 64-bit base seed used to derive reproducible scientific
        streams.
    n_scenarios : int
        Positive number of annual realizations to execute or validate.

    Returns
    -------
    tuple of int
        Independent uint64 child seeds in scenario order under the historical
        ensemble seed policy.
    """
    if type(base_seed) is not int or not 0 <= base_seed < 2**64:
        raise ValueError("Ensemble base seed must be a uint64 integer")
    if type(n_scenarios) is not int or n_scenarios < 1:
        raise ValueError("Ensemble n_scenarios must be a positive integer")
    return tuple(int(child.generate_state(1, dtype=np.uint64)[0])
                 for child in np.random.SeedSequence(base_seed).spawn(n_scenarios))


def finite_annual_number(value: Any, *, field: str, minimum: float | None = None) -> float:
    """Validate a finite JSON number with an optional lower bound.

    Parameters
    ----------
    value : object
        Input value whose representation or validity is being checked.
    field : str
        Output field name included in invalid-value errors.
    minimum : float or None, optional
        Inclusive physical lower bound, or None to permit signed values.

    Returns
    -------
    float
        Finite numeric value satisfying the requested lower bound.
    """
    if type(value) not in (int, float):
        raise ValueError(f"{field} must be a finite JSON number")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError(f"{field} must be a finite JSON number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} must be a finite JSON number")
    if minimum is not None and number < minimum:
        raise ValueError(f"{field} must be >= {minimum}")
    return number


def validate_annual_ensemble(ensemble: Mapping[str, Any]):
    """Read ordered scenario summaries with manifest and seed consistency checks.

    Parameters
    ----------
    ensemble : dict
        Historical version-2 ensemble with original scenarios and their compact
        summaries.

    Returns
    -------
    tuple of dict, numpy.ndarray and numpy.ndarray
        Index manifest, scenario costs in USD, and signed outlet removals in kg
        over the modeled year with shape (scenarios, pollutants times outlets).
    """
    if (not isinstance(ensemble, dict) or
            ensemble.get("result_schema_version") != ENSEMBLE_RESULT_SCHEMA_VERSION or
            type(ensemble.get("result_schema_version")) is not int or
            ensemble.get("run_type") != "ensemble" or
            ensemble.get("seed_policy") != ENSEMBLE_SEED_POLICY or
            ensemble.get("backend") not in ("native", "external")):
        raise ValueError("Decision support requires a Phase 12/13 ensemble result")
    count = ensemble.get("n_scenarios")
    first = ensemble.get("first_scenario_id")
    base = ensemble.get("base_seed")
    if (type(count) is not int or count < 1 or type(first) is not int or first < 0 or
            type(base) is not int):
        raise ValueError("Invalid ensemble scenario count or seed/ID metadata")
    manifest = ensemble.get("index_manifest")
    if not isinstance(manifest, dict):
        raise ValueError("Missing ensemble index manifest")
    pollutants = manifest.get("pollutants")
    outlets = manifest.get("outlet_oids")
    if any(not isinstance(v, list) or not v or
           any(not isinstance(item, str) or not item for item in v) or
           len(set(v)) != len(v) for v in (pollutants, outlets)):
        raise ValueError("Invalid or duplicated outlet/pollutant identities")
    rows = ensemble.get("scenario_summaries")
    if not isinstance(rows, list) or len(rows) != count:
        raise ValueError("Incomplete ensemble scenario summaries")
    seeds = ensemble_worker_seeds(base, count)
    costs = np.empty(count, dtype=np.float64)
    removals = np.empty((count, len(pollutants) * len(outlets)), dtype=np.float64)
    for i, row in enumerate(rows):
        if (not isinstance(row, dict) or type(row.get("scenario_id")) is not int or
                type(row.get("worker_seed")) is not int or
                row["scenario_id"] != first + i or row["worker_seed"] != seeds[i]):
            raise ValueError(f"Ensemble scenario identity or seed mismatch at index {i}")
        costs[i] = finite_annual_number(row.get("total_cost_usd"), field="total_cost_usd",
                                  minimum=0.0)
        raw = row.get("outlet_removed_mass_kg")
        if not isinstance(raw, list) or len(raw) != removals.shape[1]:
            raise ValueError(f"Invalid outlet removal shape for scenario {i}")
        removals[i] = [finite_annual_number(v, field="outlet_removed_mass_kg") for v in raw]
    # The published ensemble contains the original Phase 11 records. Check
    # that the compact summaries have not been detached from those records.
    scenarios = ensemble.get("scenarios")
    if not isinstance(scenarios, list) or len(scenarios) != count:
        raise ValueError("Incomplete ensemble original scenarios")
    for i, scenario in enumerate(scenarios):
        if (not isinstance(scenario, dict) or
                scenario.get("scenario_id") != rows[i]["scenario_id"] or
                scenario.get("worker_seed") != rows[i]["worker_seed"] or
                scenario.get("index_manifest") != manifest or
                scenario.get("backend") != ensemble["backend"] or
                scenario.get("outlet_removed_mass_kg") != rows[i]["outlet_removed_mass_kg"]):
            raise ValueError(f"Ensemble original scenario/summary mismatch at index {i}")
        responses = scenario.get("bmp_responses")
        if (not isinstance(responses, list) or
                any(not isinstance(item, dict) for item in responses)):
            raise ValueError(f"Invalid BMP responses for scenario {i}")
        final_cost = responses[-1].get("cumulative_cost_usd") if responses else 0.0
        if (type(final_cost) not in (int, float) or not math.isfinite(final_cost) or
                float(final_cost) != costs[i]):
            raise ValueError(f"Ensemble original scenario/cost mismatch at index {i}")
    return manifest, costs, removals


def export_ensemble_replays(result_file: str | Path, output_dir: str | Path) -> tuple[Path, ...]:
    """Export independently loadable Phase 2 replay artifacts from an ensemble.

    Validate *every* scenario and destination before writing any output.
    Existing files are never silently overwritten. Replay is meaningful only
    against the same generator/domain, configuration and scientific backend.

    Parameters
    ----------
    result_file : str or pathlib.Path
        Historical completed ensemble JSON containing each original replay
        record.
    output_dir : str or pathlib.Path
        Destination directory for workflow outputs.

    Returns
    -------
    tuple of pathlib.Path
        New replay files in ensemble scenario order.
    """
    from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord

    ensemble = json.loads(Path(result_file).read_text(encoding="utf-8"))
    if (not isinstance(ensemble, dict) or
            ensemble.get("result_schema_version") != ENSEMBLE_RESULT_SCHEMA_VERSION or
            ensemble.get("run_type") != "ensemble"):
        raise ValueError("Expected an annual ensemble result schema version 2")
    items = ensemble.get("scenarios")
    if not isinstance(items, list) or len(items) != ensemble.get("n_scenarios"):
        raise ValueError("Ensemble replay list has an invalid length")
    scenarios = []
    seen: set[int] = set()
    for row in items:
        if not isinstance(row, dict):
            raise ValueError("Ensemble scenario result must be an object")
        scenario = AnnualReplayRecord.from_dict(row["replay_scenario"])
        if (scenario.scenario_id != row.get("scenario_id") or
                scenario.seed != row.get("worker_seed") or
                scenario.scenario_id in seen):
            raise ValueError("Ensemble replay identity mismatch or duplicate")
        seen.add(scenario.scenario_id)
        scenarios.append(scenario)
    root = Path(output_dir).expanduser().resolve()
    paths = tuple(root / f"s{scenario.scenario_id}.json" for scenario in scenarios)
    if any(path.exists() for path in paths):
        raise FileExistsError("Refusing to overwrite an existing annual replay file")
    root.mkdir(parents=True, exist_ok=True)
    for scenario, path in zip(scenarios, paths):
        scenario.save(path)
    return paths
