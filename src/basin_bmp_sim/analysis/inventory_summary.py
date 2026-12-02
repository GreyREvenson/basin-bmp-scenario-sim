"""Ensemble statistics for arbitrary declared scalar environmental responses."""
from __future__ import annotations

import numpy as np

from basin_bmp_sim.common.validation import finite


def statistics(values):
    array = np.asarray(values, dtype=float)
    with np.errstate(over="raise", invalid="raise"):
        try:
            return {"n": len(array), "mean": finite(np.mean(array), "mean"),
                    "sample_sd": finite(np.std(array, ddof=1), "sample SD") if len(array) > 1 else None,
                    "p05": finite(np.quantile(array, .05), "p05"),
                    "p50": finite(np.quantile(array, .50), "p50"),
                    "p95": finite(np.quantile(array, .95), "p95")}
        except FloatingPointError as exc:
            raise ValueError("Nonfinite ensemble statistic") from exc


def summarize_evaluations(results, metrics):
    """Summarize independent evaluations without assuming a response direction.

    Each location and metric is summarized separately; no spatial aggregation or
    unit conversion is inferred. Sample SD is undefined for one observation.
    """
    if not results:
        raise ValueError("Cannot summarize an empty ensemble")
    ids = [r["realization_id"] for r in results]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate evaluation realization IDs")

    summary = summarize_metric_values(results, metrics)
    return {"schema_version": 1, "kind": "bmp_inventory_evaluation_summary", "n_realizations": len(results),
            "metrics": summary, **summarize_inventory_attributes(results)}


def summarize_metric_values(results, metrics):
    """Describe declared metrics for any nonempty set of evaluation records."""
    if not results:
        raise ValueError("Cannot summarize an empty ensemble")
    summary = {}
    for metric in metrics:
        quantities = ("scenario", "baseline", "change") if metric.paired_baseline else ("scenario",)
        summary[metric.name] = {location: {quantity: statistics([r["values"][metric.name][location][quantity]
                                                            for r in results]) for quantity in quantities}
                                for location in metric.location_ids}
    return summary


def summarize_inventory_attributes(results):
    """Summarize one record per physical inventory, without scientific responses."""
    costs = [r["total_cost_usd"] for r in results if r["total_cost_usd"] is not None]
    return {"bmp_count": statistics([r["bmp_count"] for r in results]),
            "total_cost_usd": {"known": len(costs), "unknown": len(results) - len(costs),
                               "known_cost_statistics": statistics(costs) if costs else None}}


def distribution(values, *, method):
    """Fixed-size histogram of observed values or a uniform reservoir."""
    a = np.asarray(values, dtype=float)
    lo, hi = float(a.min()), float(a.max())
    # Constant ensembles (including large values) are represented by a point mass.
    if lo == hi:
        return {"method": method, "sample_size": len(values), "edges": [lo, hi], "counts": [len(values)]}
    edges = np.unique(np.linspace(0., 1., 21) * hi + (1. - np.linspace(0., 1., 21)) * lo)
    counts, edges = np.histogram(a, bins=edges)
    return {"method": method, "sample_size": len(values),
            "edges": [finite(x, "histogram edge") for x in edges],
            "counts": [int(x) for x in counts],
            **({"observations": sorted(float(x) for x in a)} if len(a) <= 20 else {})}
