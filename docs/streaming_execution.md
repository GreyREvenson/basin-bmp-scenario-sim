# Streaming independent experiments

Uncertainty-informed water-quality planning often requires the distribution of predicted outcomes and the likelihood of meeting targets, not every simulated BMP inventory. The streaming runner shares the existing generation and scientific evaluation algorithms and seed policies. The original decoupled commands remain available for reuse and comparison of retained physical inventories; the coupled annual workflow remains available for strategies requiring scientific feedback during placement.

## Run an experiment

Use the existing [strategy configuration](standalone_generation.md) and [evaluation configuration](inventory_evaluation.md), including optional [crossed experiments and targets](uncertainty_experiments.md). From the repository root:

```bash
basin-bmp-stream examples/independent/strategy.yaml examples/independent/experiment.yaml outputs/stream --retention summary --workers 2 --batch-size 4 --budget-usd 2000 --quantile-sample-size 64
```

Alternatively, run `python -m basin_bmp_sim.execution.stream_inventory` with the same arguments. This tutorial uses an illustrative recharge proxy, not a calibrated model.

| Option | Meaning |
|---|---|
| `--retention summary` | Online statistics, optional quantile samples and predefined decisions; no individual records by default. |
| `--retention compact` (default) | Also retain scalar evaluation records, IDs, seeds, cost and inventory hash in SQLite. |
| `--retain-metric NAME` | Compact mode: retain only selected metric names (repeatable); online summaries still cover all declared metrics. |
| `--retention detailed` | Also retain complete physical inventories and all declared scalar evaluation records; no additional native model state or diagnostics. |
| `--detail-id ID` | Retain an individual inventory and all its scalar evaluations regardless of retention mode (repeatable). |
| `--workers N` | Process workers; default 1. |
| `--batch-size N` | Maximum inventories per checkpoint batch; default 16. |
| `--budget-usd AMOUNT` | Budget attainment criterion, distinct from physical generation budget. |
| `--cost-effectiveness METRIC LOCATION DIRECTION` | Cost per beneficial paired change, direction `increase` or `decrease`. |
| `--quantile-sample-size N` | Optional bounded pooled reservoir per metric/location/quantity; default 0 (no percentiles). |
| `--no-spatial` | Omit spatial occurrence counters. |
| `--resume` | Continue the same scientific and retention settings; worker count and batch size may change. |

If `experiment.inventory_ids` is specified, only those inventories are generated and included in the physical denominator. Each selected inventory is evaluated for every parameter set and repetition. Physical costs and implementation are counted once per inventory; scientific outcomes and joint decisions count each evaluation.

## Outputs and interpretation

A dedicated run directory contains copies of `strategy.yaml`, `evaluation.yaml`, a self-contained `resolved_strategy.yaml`, and `stream.sqlite`. Successful runs publish `summary.json` and `run_manifest.json`. SQLite stores checkpoint state, optional scalar records and optional inventories in separate tables. The manifest records source and software fingerprints, sampled parameters, seed policies, retention settings and published artifact hashes.

Online moments provide means, sample standard deviations, minima and maxima. The runner accumulates practice counts, stop reasons, known-cost statistics, spatial implementation and treatment frequencies (including zero observations), target attainment, joint budget/target attainment and optional cost-effectiveness. Unknown cost is not zero; budget attainment has lower and upper bounds when cost is missing. See [ensemble analysis](ensemble_analysis.md).

For balanced crossed experiments, pooled and conditional statistics and four descriptive variance components do not require retaining the full grid. Per-inventory scientific summaries are not retained. Variance components describe the finite experiment, not population variance estimates or dependence-aware confidence intervals. Reduction follows inventory ID order; minor floating-point differences from array-based summaries are possible.

Optional pooled 5th, 50th and 95th percentiles use a bounded, reproducible reservoir. They are exact when all observations fit, approximate otherwise, and do not consume scientific RNG. The method and sample size are reported. Conditional and cost quantiles are not computed online.

Summary-only results cannot answer arbitrary new questions: specify targets, budgets and cost-effectiveness before running. Compact mode retains scalar values for later analysis; detailed mode or selected IDs retain physical inventories. The `basin-bmp-analyze` CLI accepts a `stream_dir` strategy entry and uses the verified published summary, including summary-only runs. Targets, budget and cost-effectiveness must match the run. Online decisions are in `summary.json`. Verified retained records can be read incrementally:

```python
from basin_bmp_sim.execution.stream_inventory import (
    iter_retained_evaluations, iter_retained_inventories,
)
for row in iter_retained_evaluations('outputs/stream'):
    pass  # process retained scalar values
for inventory in iter_retained_inventories('outputs/stream'):
    pass  # process retained physical realizations
```

Read the manifest before analysis: retained metric or inventory subsets are not complete ensembles. For new post hoc decision criteria through the analysis CLI, retain decoupled directories; streaming summary comparisons use the original criteria.

## Parallelism and recovery

Each spawned worker prepares a strategy and one evaluator per parameter set. Evaluators must reset mutable state per call, rely on declared inputs and supplied RNG, and be concurrency-safe. Factories must be importable; use an `if __name__ == '__main__':` guard when invoking the parallel Python API. Common seeds across models do not establish matched physical forcing.

Inventory seeds are addressed directly without allocating the entire seed list. The parent reduces results in ID order. SQLite commits accumulator state and retained rows in one transaction per batch. A failed or interrupted batch is recomputed from its original seeds; only committed batches count. Configuration, landscape, declared assets and discoverable software are fingerprinted at batch boundaries. Detected changes invalidate the checkpoint even if the inputs are restored; changes made and reversed between checks cannot be detected. Keep inputs and code unchanged and declare all model dependencies.

Append `--resume` to the original command to recover. Do not edit the database or use simultaneous writers. Completed runs are hash-verified on resume. Failure before initial checkpoint creation requires a new directory. This is distinct from decoupled and coupled checkpoint formats.

## Scaling limits

Summary retention does not store one record per evaluation. Memory scales with prepared strategy and model state (per worker and parameter set), metric/support and spatial domains, optional reservoirs, and one batch of inventory-by-parameter/repetition results. Reduce batch size, worker count or reservoir size for large experiments. Compact/detailed SQLite storage grows with retained records, without creating a file per evaluation. Rehashing assets per batch adds I/O; larger batches reduce overhead but increase memory and recomputation after interruption.

This runner addresses independent fixed-inventory experiments, not a complete out-of-core redesign of coupled execution or the existing decoupled analysis CLI. Large-scale performance benchmarking and exact external-storage quantiles remain outstanding. More simulations reduce Monte Carlo sampling error, not epistemic or structural uncertainty itself.

## Graphical reporting

See [graphical reporting and optional BMP-level attribution](graphical_reporting.md) for the reporting CLI, cumulative implementation-response trajectories, and their assumptions. Attributed prefix changes are not necessarily independently simulated partial-inventory responses.
