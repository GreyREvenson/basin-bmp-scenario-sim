# Read and generate study figures

After a successful study run, `basin-bmp-report OUTPUT_DIR` analyzes the saved strategy results and writes the default report under `OUTPUT_DIR/report/`. Install the reporting extra for these commands, or the native extra for the bundled annual models and reporting. See [study execution](study_execution.md#reporting) for reporting from an archived study or writing a second report.

Start with `report/decision_report.json` to inspect the numbers behind the comparison. In each strategy, physical implementation counts refer to inventories. Attainment fractions refer to scientific evaluations, which may include several parameter sets or repetitions for the same inventory. In East Fork, a paired `TN_export` change of −100 kg/yr means modeled annual export decreased by 100 kg relative to that evaluation's baseline. Check each target's quantity, unit, operator and threshold before interpreting its attainment fraction.

Open `report/figures/plot_index.json`. Entries under `plots` give the SVG filename, plot family and title, with metric, location, strategy or sample information where applicable. The index also gives the decision report's hash. Check `skipped` for recorded reasons. For example, in the statistical deterministic East Fork study, the three baseline TN export values for `up_to_20_placements` are identical. The index records the constant value and sample size, and the scenario and change distributions show the variation among those inventories. A family can also be absent when the study omits it or its inputs.

## Which figures to expect

The default is to generate every applicable plot family. To select figures in advance, set `plots.kinds`, `plots.metric` or `plots.location` in the study. To render a subset from an existing `decision_report.json`, use `basin-bmp-plot` with a new figure directory. See the [plotting command](advanced_commands.md#analysis-and-figures).

| Plot family | Information and requirements |
|---|---|
| `trajectory` | Signed cumulative change vs BMP count and known cumulative cost, for explicitly requested attributed paths |
| `budget` | Empirical attainment at the last affordable prefix for each predefined budget and target. Strategies with matching target definitions appear together |
| `distribution` | Scenario, baseline and paired change distributions, with target thresholds. Small samples show observed values and frequencies. Constant retained observations are recorded in the plot index without a histogram |
| `envelope` | Attributed response at fixed count or cost grid points. Median, 25–75% and 5–95% bands in absolute or explicitly normalized units |
| `threshold` | Attainment versus required percentage change in paired baseline at selected budgets |
| `heatmap` | Empirical attainment across the full budget × percentage-threshold grid |
| `variance` | Descriptive variance shares across inventory, parameter set, interaction and within-cell variation for a balanced crossed experiment |
| `conditional` | Target attainment by sampled parameter set |
| `tradeoff` | Mean cost versus target attainment or each configured objective. Objective plots mark strategies that are nondominated in the full objective space |
| `effectiveness` | Mean cost per beneficial unit, conditional on known cost and strictly favorable change. Included evaluation counts are recorded |

For a streaming study, set a positive `streaming.quantile_sample_size` before execution to include pooled distributions in the standard report. Its histogram records how many outcomes were sampled and whether the sample contains the whole ensemble. Target attainment uses all evaluated outcomes. For decoupled runs the distribution uses the retained individual evaluations. Cost and target comparisons are empirical summaries of the configured experiment. Repeated evaluations can share inventories or scientific parameters. The spread describes sampled outcomes. GIS frequency tables can be joined to the source feature geometry for mapping.

## Attributed cumulative implementation-response trajectories

If a scientific model provides per-BMP environmental impact estimates that reconcile with the overall paired modeled change, the framework can accumulate those signed impacts and costs along an assumed implementation sequence without executing the scientific model again. The default is the inventory generation order. It is an arbitrary ordering for presentation unless it reflects a specified implementation sequence. Scientific effects themselves can depend on the order and interactions among practices. Contributions may be positive or negative, and a cumulative curve need not be monotonic. Water-quality load reductions have negative scenario-minus-baseline change. Other metrics may have a different preferred direction.

An intermediate point is an **attributed prefix change**, the sum of modeled contributions assigned to the first placements in the sequence. For example, an upstream BMP can change the load available for treatment by a downstream wetland. A model that attributes contributions using the completed inventory may allocate interaction effects differently from a separate simulation of a partial inventory. The bundled annual evaluator attributes signed changes in delivered loads during placement accounting, including changes on fields receiving manure. The illustrative recharge evaluator accounts for overlapping treatments in sequence.

Users may alternatively execute their model on successive valid subsets of the physical inventory (even after adding each BMP), under appropriately matched scientific forcing and parameters. For a complex watershed model or large ensemble, these repeated full-model evaluations may be computationally expensive. To obtain independently simulated prefixes, prepare each physical subset with consistent IDs, counts, cost and design fields and the same landscape identity, then evaluate it with the chosen model.

## Enable optional attribution and bounded reporting

Request attribution in the evaluation YAML.

```yaml
trajectory:
  budgets_usd: [0, 5000, 10000, 20000]
  sample_size: 20
```

`budgets_usd` is optional, must be strictly increasing and nonnegative, and requires configured targets on paired `change` or `scenario` quantities. `sample_size` is optional (default 20, range 0–1000). It selects paths by the earliest evaluation IDs in lexicographic order. Interpret them as examples of individual paths. A value of zero disables retention of individual paths while retaining budget attainment counters. Both decoupled and streaming execution support these settings. In streaming, the summary stores bounded path samples and budget counters. To retain individual BMP impacts, choose detailed retention or select inventory IDs with `streaming.detail_ids`. In decoupled evaluation each attributed record is stored alongside its paired metric values.

At each budget, the last affordable prefix ends immediately before the first placement that would exceed the budget, or at the final placement if all fit. The zero-BMP baseline is available before any placement, and zero-cost placements are included if affordable in the prefix. The final affordable point uses the actual paired modeled outcome when all practices fit. Unknown costs produce conservative lower and upper bounds for attainment. To assess modeled outcomes for distinct budget-constrained implementation strategies, generate and evaluate them separately, then compare their results. A budget curve can decline if later practices have unfavorable attributed changes.

## Optional model attribution contract

An evaluator is a callable `(inventory, rng) -> metric values` with required `metric_specs` declarations. The returned evaluator may additionally expose an `evaluate_with_impacts(inventory, rng)` callable attribute. It returns `(metric_values, impacts)`, where `impacts` is an ordered list with one entry per placement. An entry for TN and TP export at one outlet looks like this.

```python
{
    "placement_id": 1,
    "changes": {"TN_export": {"1": -12.5}, "TP_export": {"1": -0.8}}
}
```

Include all paired metrics and their declared locations. Values are signed scenario-minus-baseline in canonical metric units, finite, and must sum to the overall paired change within a numerical tolerance for cancellation. Reconciliation checks the sum. The evaluator author is responsible for the scientific meaning of the attribution rule. The attributed and ordinary call should use identical scientific assumptions and RNG policy. The framework rejects unsupported attribution requests and inconsistent contributions. Models without individual impact attribution still support the other applicable graphs.

## Normalized response grids and ensemble envelopes

The optional `response_grids` block extends the trajectory configuration with predeclared grid points. The example below uses annual nitrogen reduction. If you name a target, declare it as a favorable, nonzero paired change in the evaluation.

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

Declare `direction` explicitly (`increase` or `decrease`). Favorable changes are positive and unfavorable changes are negative. The absolute response uses the declared metric unit. Percentage of baseline is 100 times the favorable change divided by the **individual evaluation's positive paired baseline**. Percentage of target is 100 times the favorable change divided by the magnitude of the named fixed change target. Each evaluation is normalized before aggregation. Zero or negative baselines are undefined for percentage-of-baseline values. Absolute and target-normalized values remain available. The percent threshold grid can include negative thresholds for outcomes permitting deterioration. Thresholds and BMP counts must be strictly increasing. Thresholds require budgets.

A count point uses the first requested number of placements, or the completed inventory when the requested count exceeds its length. A budget point uses the last affordable prefix. Zero-cost placements may be included at zero budget. If any implementation cost is unknown, the affordable prefix is treated as unknown. All evaluations contribute to each threshold's attained/unknown counts and lower/upper empirical fractions. Undefined baselines and unknown costs contribute to uncertainty in those bounds. The grid is evaluated once per completed scientific realization and does not execute the model again. Budget curves need not be monotonic with adverse impacts.

`envelope_sample_size` (1–10,000, default 1,000) bounds the number of complete grid response vectors retained per metric/location. The deterministic hash-priority sample uses evaluation identity, so it is independent of processing order and scientific RNG. Quantiles are exact when all evaluations fit and sample-based otherwise. The report records pointwise valid and sampled denominators. These percentile envelopes describe variation among outcomes. The threshold and heatmap counts always use every evaluation, independently of either trajectory or envelope sample size. Each heatmap cell corresponds to a configured budget and threshold. Threshold curves show up to six budgets for legibility.

Small experiments may yield unstable variance shares and attainment fractions. Inspect the evaluation and parameter-set counts before drawing conclusions. The [East Fork guide](../examples/east_fork/readme.md) gives the experiment size and purpose of each worked example.
