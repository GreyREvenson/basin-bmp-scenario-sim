"""Population statistics for the historical annual ensemble result format."""
from __future__ import annotations
from typing import Any, Mapping, Sequence
import numpy as np
from basin_bmp_sim.outputs.annual_ensemble import (
    ENSEMBLE_RESULT_SCHEMA_VERSION, ENSEMBLE_SEED_POLICY, ensemble_worker_seeds,
)

def population_statistics(data: np.ndarray) -> dict[str, Any]:
    """Cross-scenario descriptive statistics, axis 0 is always realization.

    Parameters
    ----------
    data : np.ndarray
        Aligned numerical response values with realization along axis zero.

    Returns
    -------
    dict
        Population moments, extrema and empirical quantiles along the
        realization axis.
    """
    values = np.asarray(data, dtype=np.float64)
    if values.ndim < 1 or values.shape[0] == 0 or not np.isfinite(values).all():
        raise ValueError("Ensemble statistics require nonempty finite scenario values")
    quantiles = np.percentile(values, [5, 50, 95], axis=0)

    def as_json(value):
        """Convert NumPy statistics into JSON-compatible scalar or list values.

        Parameters
        ----------
        value : numpy.ndarray or numpy scalar
            Computed statistic, retaining any pollutant and outlet dimensions.

        Returns
        -------
        float or list
            JSON-compatible representation preserving array nesting.
        """
        return np.asarray(value).tolist()

    return {
        "mean": as_json(values.mean(axis=0)),
        "std_population": as_json(values.std(axis=0, ddof=0)),
        "min": as_json(values.min(axis=0)),
        "max": as_json(values.max(axis=0)),
        "p05": as_json(quantiles[0]),
        "median": as_json(quantiles[1]),
        "p95": as_json(quantiles[2]),
    }


def summarize_ensemble(records: Sequence[Mapping[str, Any]], *,
                       backend: str, base_seed: int, first_scenario_id: int,
                       include_scenarios: bool = True) -> dict[str, Any]:
    """Validate index identity and compute signed, model-neutral summaries.

    Flattened arrays retain Phase 11 row-major order. Statistics are across
    independent annual stochastic realizations, *not* temporal variation.
    No negative load reduction is clipped. Percentiles use NumPy linear
    interpolation; standard deviations use the population denominator N.

    Parameters
    ----------
    records : Sequence[Mapping[str, Any]]
        Verified annual realization or strategy records with aligned
        response arrays.
    backend : str
        Identifier of the scientific backend recorded in the historical
        result schema.
    base_seed : int
        Unsigned base seed recorded for the annual ensemble.
    first_scenario_id : int
        First one-based annual realization identifier.
    include_scenarios : bool
        Whether to retain individual scenario records alongside aggregate
        statistics.

    Returns
    -------
    dict
        Annual ensemble summaries with index provenance and optional
        individual scenarios.
    """
    if not records:
        raise ValueError("Ensemble must contain at least one scenario")
    domain = records[0]["index_manifest"]
    if not isinstance(domain, dict):
        raise ValueError("Ensemble index manifest must be an object")
    try:
        n_parcels = len(domain["parcel_ids"])
        n_pollutants = len(domain["pollutants"])
        n_outlets = len(domain["outlet_oids"])
    except (KeyError, TypeError) as exc:
        raise ValueError("Ensemble index manifest is missing required identities") from exc
    if min(n_parcels, n_pollutants, n_outlets) < 1:
        raise ValueError("Ensemble domain must contain parcels, pollutants and outlets")

    baseline_rows, current_rows, outlet_rows = [], [], []
    counts, costs, rows = [], [], []
    identities: set[int] = set()
    expected_seeds = ensemble_worker_seeds(base_seed, len(records))
    for index, record in enumerate(records):
        if record.get("index_manifest") != domain:
            raise ValueError("Ensemble scenarios have incompatible index manifests")
        if record.get("backend") != backend or record.get("result_schema_version") != 1:
            raise ValueError("Ensemble scenarios have incompatible backend or result schemas")
        scenario_id = record.get("scenario_id")
        seed = record.get("worker_seed")
        if (type(scenario_id) is not int or scenario_id in identities or
                type(seed) is not int or scenario_id != first_scenario_id + index or
                seed != expected_seeds[index]):
            raise ValueError("Ensemble scenario identities or seeds disagree with the schedule")
        identities.add(scenario_id)
        replay = record.get("replay_scenario")
        if (not isinstance(replay, dict) or replay.get("scenario_id") != scenario_id or
                replay.get("seed") != seed):
            raise ValueError("Ensemble replay metadata disagrees with scenario identity")
        responses = record.get("bmp_responses")
        if not isinstance(responses, list):
            raise ValueError("Ensemble scenario BMP responses must be a list")
        n_bmps = len(responses)
        if not isinstance(replay.get("placements"), list) or len(replay["placements"]) != n_bmps:
            raise ValueError("Ensemble BMP response count disagrees with replay placements")
        total_cost = float(responses[-1]["cumulative_cost_usd"]) if responses else 0.0
        if not np.isfinite(total_cost) or total_cost < 0:
            raise ValueError("Ensemble cost must be finite and nonnegative")
        expected = (("baseline_load_rate_kg_ha_yr", baseline_rows, n_parcels * n_pollutants),
                    ("current_load_rate_kg_ha_yr", current_rows, n_parcels * n_pollutants),
                    ("outlet_removed_mass_kg", outlet_rows, n_pollutants * n_outlets))
        for name, target, size in expected:
            values = np.asarray(record.get(name), dtype=np.float64)
            if values.ndim != 1 or values.size != size or not np.isfinite(values).all():
                raise ValueError(f"Ensemble {name} has incompatible shape or nonfinite values")
            target.append(values)
        counts.append(n_bmps)
        costs.append(total_cost)
        rows.append({
            "scenario_id": scenario_id,
            "worker_seed": seed,
            "bmp_count": n_bmps,
            "total_cost_usd": total_cost,
            "outlet_removed_mass_kg": outlet_rows[-1].tolist(),
        })

    summary = {
        "result_schema_version": ENSEMBLE_RESULT_SCHEMA_VERSION,
        "run_type": "ensemble",
        "backend": backend,
        "seed_policy": ENSEMBLE_SEED_POLICY,
        "base_seed": base_seed,
        "first_scenario_id": first_scenario_id,
        "n_scenarios": len(records),
        "index_manifest": domain,
        "statistics": {
            "bmp_count": population_statistics(np.asarray(counts)),
            "total_cost_usd": population_statistics(np.asarray(costs)),
            "outlet_removed_mass_kg": {
                "shape": [n_pollutants, n_outlets],
                **population_statistics(np.stack(outlet_rows)),
            },
            "baseline_load_rate_kg_ha_yr": {
                "shape": [n_parcels, n_pollutants],
                **population_statistics(np.stack(baseline_rows)),
            },
            "current_load_rate_kg_ha_yr": {
                "shape": [n_parcels, n_pollutants],
                **population_statistics(np.stack(current_rows)),
            },
        },
        "scenario_summaries": rows,
    }
    if include_scenarios:
        summary["scenarios"] = list(records)
    return summary
