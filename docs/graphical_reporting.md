# Graphical reporting for independent BMP experiments

The native annual workflow continues to produce its original cumulative BMP count/cost versus pollutant reduction plots. Independent and streaming workflows use the same model-agnostic decision report for graphics. They consume declared scalar metrics and optional ordered BMP contributions from the selected evaluator.

Install the optional plotting dependency with `python -m pip install -e ".[reporting]"` (the native extra already includes matplotlib). After `basin-bmp-run`, execute:

```bash
basin-bmp-report outputs/study
```

SVGs under `report/figures/` are indexed in `plot_index.json`, which records their meaning, applicable metric/target and source report hash. Set `plots.kinds`, `plots.metric`, and `plots.location` in the study YAML to restrict output. For replotting an existing decision report without reanalysis, see the [advanced plotting command](advanced_commands.md#analysis-and-figures).

For developers, figure rendering is centralized in
`src/basin_bmp_sim/analysis/reporting/`: `inventory_figures.py` produces the
independent study plots; `annual_trajectory_figures.py`,
`annual_comparison_figures.py` and `annual_uncertainty_figures.py` render native
annual and coupled-ensemble results. Numerical BMP summaries are in
`analysis/annual/bmp_summaries.py`; persisted annual trajectory validation and
I/O are in `outputs/annual_trajectories.py`. The plotting CLI and two primary
study commands retain their existing entry points. These source moves preserve
the generated plot names, plot indexes and scientific output formats. See the
[import migration table](terminology.md#python-import-changes-and-compatibility)
for custom Python scripts.

| Plot family | Information and requirements |
|---|---|
| `trajectory` | Signed cumulative change vs BMP count and known cumulative cost, for explicitly requested attributed paths |
| `budget` | Empirical attainment at the last affordable prefix for each predefined budget and target; strategies with matching target definitions appear together |
| `distribution` | Scenario, baseline and paired change distributions, with target thresholds; small samples show observed values and frequencies; constant retained observations are recorded in the plot index without a histogram |
| `envelope` | Attributed response at fixed count or cost grid points; median, 25–75% and 5–95% bands in absolute or explicitly normalized units |
| `threshold` | Attainment versus required percentage change in paired baseline at selected budgets |
| `heatmap` | Empirical attainment across the full budget × percentage-threshold grid |
| `variance` | Four descriptive finite-ensemble crossed variance components for balanced experiments; not causal sensitivity indices |
| `conditional` | Target attainment by sampled parameter set |
| `tradeoff` | Mean cost vs empirical attainment; mean cost vs each configured objective, marking nondominated strategies in the full objective space |
| `effectiveness` | Mean cost per beneficial unit, conditional on known cost and strictly favorable change; included evaluation counts are recorded |

Available graphs are generated; missing information is not inferred. In particular, a summary-only streaming experiment must set `streaming.quantile_sample_size` to include distributions. The histogram reports its sample size and method; an approximate histogram is not an exact target probability. Target attainment uses all evaluations, not the reservoir. Graphs describe empirical ensemble outcomes, not independence-based confidence intervals or independently validated forecasts. No geographic aggregation is inferred. Existing GIS frequency tables can be joined to the source parcel or feature data in a GIS.

## Attributed cumulative implementation-response trajectories

If a scientific model provides per-BMP environmental impact estimates that reconcile with the overall paired modeled change, the framework can accumulate those signed impacts and costs along an assumed implementation sequence without executing the scientific model again. The default is the inventory generation order. It is an arbitrary ordering for presentation unless it reflects a specified implementation sequence. Scientific effects themselves can depend on the order and interactions among practices. Contributions may be positive or negative, and a cumulative curve need not be monotonic. Water-quality load reductions have negative scenario-minus-baseline change; other metrics may have a different preferred direction.

Intermediate points are **attributed prefix changes**, not necessarily independently simulated responses to partial inventories. For example, an upstream BMP can change the load available for treatment by a downstream wetland. A model that attributes contributions using the completed inventory may allocate interaction effects differently from a separate simulation of a partial inventory. The bundled annual evaluator attributes each actual signed delivered-load change as it completes the existing scientific placement accounting, including induced manure-receiving-field changes. The illustrative recharge evaluator accounts for overlapping treatments in sequence.

Users may alternatively execute their model on successive valid subsets of the physical inventory (even after adding each BMP), under appropriately matched scientific forcing and parameters. For a complex watershed model or large ensemble, these repeated full-model evaluations may be computationally expensive. This reporting workflow does not automatically orchestrate subset simulations or claim equivalence to them. A physical subset must have consistent IDs, counts, cost and design fields, and retain the appropriate landscape identity. Any model-specific interactions or path dependence must be considered.

## Enable optional attribution and bounded reporting

In an evaluation YAML file, add:

```yaml
trajectory:
  budgets_usd: [0, 5000, 10000, 20000]
  sample_size: 20
```

`budgets_usd` is optional, must be strictly increasing and nonnegative, and requires configured targets on paired `change` or `scenario` quantities. `sample_size` is optional (default 20, 0–1000); it retains the lexicographically earliest evaluation IDs for trajectory plotting, not a random or representative sample. A value of zero disables retention of individual paths while retaining budget attainment counters. The same configuration works with both decoupled and streaming execution; it is not necessary to retain all individual outputs to produce these graphs. Summary-only mode keeps bounded path samples and budget counters, not all individual attributed impacts. Compact mode retains the selected scalar responses but not individual BMP impacts; detailed mode and explicitly retained IDs retain those impacts. In decoupled evaluation each attributed record is stored alongside its paired metric values.

At each budget, the last affordable prefix is selected; this does not skip an unaffordable practice to search for cheaper practices later in the sequence. The zero-BMP baseline is available before any placement, and zero-cost placements are included if affordable in the prefix. The final affordable point uses the actual paired modeled outcome when all practices fit. Unknown costs produce conservative lower and upper bounds for attainment; they are never treated as zero. These budget curves are not optimization or estimates from independently regenerated budget-specific strategies. To assess actual performance of distinct budget-constrained implementation strategies, generate and evaluate them separately, then compare their results. A budget curve can decline if later practices have unfavorable attributed changes.

## Optional model attribution contract

An evaluator remains a callable `(inventory, rng) -> metric values` with required `metric_specs` declarations. The returned evaluator may additionally expose an `evaluate_with_impacts(inventory, rng)` callable attribute. It returns `(metric_values, impacts)`, where `impacts` is an ordered list with one entry per placement:

```python
{
    "placement_id": 1,
    "changes": {"TN_export": {"1": -12.5}, "TP_export": {"1": -0.8}}
}
```

This example assumes exactly two paired metrics at outlet `1`; include all paired metrics and their declared locations. Unpaired metrics do not have a change attribution contract. Values are signed scenario-minus-baseline in canonical metric units, finite, and must sum to the overall paired change within a numerical tolerance for cancellation. The evaluator is responsible for a scientifically meaningful attribution rule; validation of reconciliation does not establish a unique or causal allocation. The attributed and ordinary call should use identical scientific assumptions and RNG policy. The framework rejects unsupported attribution requests or inconsistent contributions, rather than silently substituting an approximation. Models without individual impact attribution still support the other applicable graphs.

## Normalized response grids and ensemble envelopes

The optional `response_grids` block extends the trajectory configuration with predeclared grid points. Example for an annual nitrogen reduction metric (the named target is optional and must already be declared as a favorable nonzero paired change):

```yaml
trajectory:
  budgets_usd: [0, 50000, 100000, 200000]
  sample_size: 20
  envelope_sample_size: 1000
  response_grids:
    - metric: TN_export
      location: '1'
      direction: decrease
      bmp_counts: [0, 25, 50, 100]
      thresholds_percent: [0, 0.5, 1, 2, 3]
      target: nitrogen_reduction
```

Declare `direction` explicitly (`increase` or `decrease`); favorable changes are positive and unfavorable changes are negative. The absolute response uses the declared metric unit. Percentage of baseline is 100 times the favorable change divided by the **individual evaluation's positive paired baseline**; percentage of target is 100 times the favorable change divided by the magnitude of the named fixed change target. Normalization precedes aggregation; a ratio of ensemble means is not used. Zero or negative baselines are undefined for percentage-of-baseline plots and counts; absolute and target-normalized values remain available. The percent threshold grid can include negative thresholds for outcomes permitting deterioration. Thresholds and BMP counts must be strictly increasing. Thresholds require budgets.

A count point uses the first requested number of placements, or the completed inventory when the requested count exceeds its length. A budget point uses the last affordable prefix; zero-cost placements may be included at zero budget. If any implementation cost is unknown, the affordable prefix is treated as unknown, conservatively. All evaluations contribute to each threshold's attained/unknown counts and lower/upper empirical fractions; undefined baselines and unknown costs are not successes. The grid is evaluated once per completed scientific realization and does not execute the model again. Budget curves need not be monotonic with adverse impacts.

`envelope_sample_size` (1–10,000, default 1,000) bounds the number of complete grid response vectors retained per metric/location. The deterministic hash-priority sample uses evaluation identity, not simulation RNG or processing order. If all evaluations fit, quantiles are exact; otherwise they are approximate, based on that sample. Pointwise valid and sampled denominators are recorded; these percentile envelopes describe outcome variability, not confidence intervals. The threshold and heatmap counts always use every evaluation, independently of either trajectory or envelope sample size. Heatmap axes are discrete grids, not interpolated response surfaces; threshold curves show up to six budget levels for legibility.

The plot index records constant retained distributions, zero-variance outcomes and identical conditional attainment fractions rather than producing misleading figures. Comparative trade-offs and effectiveness require at least two eligible strategies. Small experiments may produce unstable descriptive variance shares and empirical probabilities; parameter-set counts are displayed. Use the larger stochastic East Fork demonstration for these analyses and the small smoke test to verify software behavior.
