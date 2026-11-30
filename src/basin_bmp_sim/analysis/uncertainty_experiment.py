"""Descriptive analysis of balanced independent inventory experiments."""
from __future__ import annotations

import numpy as np

from basin_bmp_sim.analysis.inventory_summary import statistics, summarize_inventory_attributes
from basin_bmp_sim.interfaces.inventory_evaluation import fields, finite, text


def parse_targets(rows, metrics):
    """Validate named inclusive thresholds against explicitly declared metrics."""
    if not isinstance(rows, list):
        raise ValueError("targets must be a list")
    specs = {m.name: m for m in metrics}
    seen, targets = set(), []
    for row in rows:
        fields(row, {"name", "metric", "location", "quantity", "operator", "threshold"}, set(), "target")
        name, metric, location, quantity, operator = (text(row[k], k) for k in
                                                      ("name", "metric", "location", "quantity", "operator"))
        if name in seen:
            raise ValueError("Duplicate target name")
        if metric not in specs or location not in specs[metric].location_ids:
            raise ValueError("Target metric or location is not declared")
        if quantity not in (("scenario", "baseline", "change") if specs[metric].paired_baseline else ("scenario",)):
            raise ValueError("Target quantity is not declared")
        if operator not in ("<=", ">="):
            raise ValueError("Target operator must be <= or >=")
        seen.add(name)
        targets.append(dict(row, threshold=finite(row["threshold"], "threshold")))
    return targets


def summarize_targets(results, targets):
    """Empirical attainment fractions; no independence-based confidence intervals."""
    if not results:
        raise ValueError("Cannot summarize targets for an empty ensemble")
    summary = {}
    for target in targets:
        def hit(r):
            value = r["values"][target["metric"]][target["location"]][target["quantity"]]
            return value <= target["threshold"] if target["operator"] == "<=" else value >= target["threshold"]

        count = sum(hit(r) for r in results)
        summary[target["name"]] = {"definition": target, "n": len(results), "attained": count,
                                   "fraction": count / len(results)}
    return summary


def crossed_variance(values):
    """Exact population variance partition of a finite balanced O x I x R grid.

    These are descriptive sums of squares, not unbiased population variance
    components or causal/Sobol indices. In particular, noisy cell means may
    contain within-cell sampling error.
    """
    a = np.asarray(values, dtype=float)
    if a.ndim != 3 or not a.size or not np.isfinite(a).all():
        raise ValueError("Expected finite nonempty parameter-set x inventory x repeat grid")
    with np.errstate(over="raise", invalid="raise"):
        try:
            centered = a - a.mean()
            cells = centered.mean(axis=2)
            grand = centered.mean()
            outer, inventory = cells.mean(axis=1), cells.mean(axis=0)
            components = {
                "between_parameter_sets": np.mean((outer - grand)**2),
                "between_inventories": np.mean((inventory - grand)**2),
                "parameter_inventory_interaction": np.mean((cells - outer[:, None] - inventory[None, :] + grand)**2),
                "within_combination": np.mean((centered - cells[:, :, None])**2),
            }
            total = finite(np.mean((centered - grand)**2), "total variance")
            return {"population_variance": total,
                    "components": {k: finite(v, k) for k, v in components.items()},
                    "fractions": {k: finite(v / total, k) if total > 0 else None for k, v in components.items()}}
        except FloatingPointError as exc:
            raise ValueError("Nonfinite experiment variance") from exc


def summarize_experiment(results, metrics, inventory_ids, parameter_sets, replicates, targets):
    """Summarize a complete balanced grid and count physical costs only once."""
    rows = {}
    physical = {}
    for row in results:
        key = (row["parameter_set_id"], row["realization_id"], row["replicate_id"])
        if key in rows:
            raise ValueError("Duplicate experiment evaluation ID")
        rows[key] = row
        i = row["realization_id"]
        if i in physical and any(row[k] != physical[i][k] for k in ("inventory_sha256", "bmp_count", "total_cost_usd")):
            raise ValueError("Physical inventory changed across experiment evaluations")
        physical[i] = row
    expected = [(o, i, r) for o in range(1, parameter_sets + 1) for i in inventory_ids for r in range(1, replicates + 1)]
    if set(rows) != set(expected):
        raise ValueError("Experiment grid is incomplete or contains unexpected IDs")
    unique = summarize_inventory_attributes(list(physical.values()))
    summary = {"schema_version": 1, "kind": "bmp_inventory_uncertainty_summary",
               "n_realizations": len(inventory_ids), "n_evaluations": len(expected),
               "parameter_sets": parameter_sets, "replicates": replicates,
               "bmp_count": unique["bmp_count"], "total_cost_usd": unique["total_cost_usd"], "metrics": {}}
    for metric in metrics:
        locations = summary["metrics"][metric.name] = {}
        for location in metric.location_ids:
            quantities = locations[location] = {}
            for quantity in (("scenario", "baseline", "change") if metric.paired_baseline else ("scenario",)):
                a = np.array([rows[key]["values"][metric.name][location][quantity] for key in expected]).reshape(
                    parameter_sets, len(inventory_ids), replicates)
                quantities[quantity] = {"pooled": statistics(a.ravel()), "variance": crossed_variance(a),
                                        "by_parameter_set": {str(o): statistics(a[o-1].ravel()) for o in range(1, parameter_sets+1)},
                                        "by_inventory": {str(i): statistics(a[:, j, :].ravel()) for j, i in enumerate(inventory_ids)}}
    if targets:
        summary["targets"] = summarize_targets(results, targets)
        summary["targets_by_parameter_set"] = {str(o): summarize_targets([r for r in results if r["parameter_set_id"] == o], targets)
                                               for o in range(1, parameter_sets+1)}
    return summary


def compare_matched_evaluations(left, right, left_metrics, right_metrics):
    """Describe right-minus-left contrasts for matching inventory/seed experiments.

    Callers supply verified evaluation records and their respective metric
    declarations. Matching seed IDs is a reproducibility check, not evidence
    that distinct scientific models draw the same environmental conditions.
    """
    if not left or not right or not left_metrics or set(left_metrics) != set(right_metrics):
        raise ValueError("Comparison requires nonempty results and matching metric declarations")

    def index(results):
        indexed = {}
        for row in results:
            key = (row.get("parameter_set_id"), row["realization_id"], row.get("replicate_id"))
            if key in indexed:
                raise ValueError("Duplicate comparison evaluation ID")
            if not row.get("inventory_sha256"):
                raise ValueError("Comparison requires inventory content hashes")
            indexed[key] = row
        return indexed

    a, b = index(left), index(right)
    if a.keys() != b.keys():
        raise ValueError("Comparison requires matching evaluation IDs")
    for key in a:
        if any(a[key][k] != b[key][k] for k in ("inventory_sha256", "evaluation_seed")):
            raise ValueError("Comparison requires identical inventory contents and evaluation seeds")
    result = {}
    for metric in left_metrics:
        result[metric.name] = {location: {
            quantity: statistics([finite(b[key]["values"][metric.name][location][quantity]
                                         - a[key]["values"][metric.name][location][quantity], "comparison difference")
                                  for key in a])
            for quantity in (("scenario", "baseline", "change") if metric.paired_baseline else ("scenario",))}
            for location in metric.location_ids}
    return {"n_matched_evaluations": len(a), "contrast": "right_minus_left", "metrics": result}
