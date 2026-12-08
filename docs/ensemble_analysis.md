# Ensemble analysis and graphical reporting

[Repository overview](../readme.md) · [Uncertainty methods and figures](uncertainty_analysis.md) · [Execution](study_execution.md)

Analyze a completed study with `basin-bmp-report OUTPUT_DIR`. The default report contains `report/decision_report.json` and `report/figures/plot_index.json`. This guide defines those summaries and the optional trajectory calculations. The [conceptual figures](uncertainty_analysis.md#ensemble-analysis-figure) explain their scientific interpretation using a hypothetical experiment.

## Analyze completed runs

For manual runs or another report configuration, use a new report path outside the input directories:

```bash
basin-bmp-analyze analysis.yaml outputs/comparison/decision_report.json
basin-bmp-plot outputs/comparison/decision_report.json outputs/comparison/figures
```

The analyzer reads completed, hash-verified inventories/evaluations or streaming summaries without rerunning the model. YAML paths are relative to the YAML file. Physical-only analysis needs `schema_version: 1` and `strategies` entries with `name` and `inventory_dir`; add `evaluation_dir` for environmental outcomes. For example:

```yaml
schema_version: 1
strategies:
  - name: cover_crops
    inventory_dir: outputs/cover_crop_inventories
    evaluation_dir: outputs/cover_crop_evaluation
  - name: mixed_practices
    inventory_dir: outputs/mixed_inventories
    evaluation_dir: outputs/mixed_evaluation
budget_usd: 100000
targets:
  - name: nitrogen_goal
    metric: TN_export
    location: outlet-A
    quantity: scenario
    operator: '<='
    threshold: 9500
cost_effectiveness:
  metric: TN_export
  location: outlet-A
  quantity: change
  direction: decrease
objectives:
  - metric: TN_export
    location: outlet-A
    quantity: scenario
    direction: decrease
  - metric: TP_export
    location: outlet-A
    quantity: scenario
    direction: decrease
scientific_comparability_confirmed: true
```

Use the exact metric/location declarations from the completed runs. The values above are illustrative. Metrics must have matching units and spatial/temporal supports, and costs must have comparable accounting periods and dollar bases. Decoupled records support new analysis targets, cost-effectiveness settings and objectives after execution. A report budget tests affordability; it does not regenerate or alter inventories.

A streaming entry uses `{name, stream_dir}`. Its targets, budget and cost-effectiveness settings must match those used during execution, including in compact or detailed retention mode. The analyzer consumes the published summary, not a potentially incomplete subset of retained records. New mean-based environmental objectives may use any declared metric/quantity. Streaming and decoupled entries may be combined when their evaluated populations and scientific assumptions are comparable.

The analyzer verifies manifests, result/inventory linkage, configuration identities, metric schemas, paired changes, costs/counts and complete experiment grids as applicable. Streaming comparisons also verify the database, summary and checkpoint identity. Original scientific models and landscapes need not be reopened. Verification establishes artifact consistency; scientific validity requires evidence appropriate to the application. Decoupled analysis holds records in memory, while streamed comparison uses published summaries and metadata. See [study execution](study_execution.md) for retention and provenance.

## Response distributions and target attainment

For each metric/location, ordinary decoupled summaries report count, mean, sample standard deviation and empirical 5th, 50th and 95th percentiles for `scenario` and, where paired, `baseline` and `change`. Change is **scenario minus baseline**. Aggregating spatial values requires a meaningful scientific rule; matching numeric units alone is insufficient.

Targets declare metric, location, quantity, inclusive `<=` or `>=`, and a threshold in the metric's units. Reports include individual targets, their intersection and conditional fractions by parameter set. Fractions describe the configured sample and assumptions. The [finite-grid variance partition](uncertainty_analysis.md#summaries-and-finite-grid-variance-partition) describes variation among inventories, parameter sets, their interaction and within-combination replicates. Shared inputs make evaluations dependent; pooled sample size is not a basis for independent-draw confidence intervals.

For example, a paired decline from 120 to 100 kg/yr gives `change = -20`; `change <= -20` is attained exactly. With `direction: decrease`, the beneficial change is 20 kg/yr. An unknown implementation cost still permits environmental attainment, but contributes only to the upper affordability bound and produces no cost-per-benefit ratio.

### Physical implementation and GIS

Decoupled rows expose `implementation` for all generated inventories, including empty ones. Evaluated decoupled rows and streaming rows also expose `evaluated_implementation` for the distinct inventories actually evaluated. Streaming omits `implementation` because unselected inventories may never be generated. Each physical inventory contributes once to BMP counts and costs regardless of scientific repetitions. Costs are summarized over known values; unknown is not zero.

| Table | Interpretation |
|---|---|
| `parcels` | All declared parcels, including zero occurrences. `host_fraction` records any BMP hosted there; `treated_fraction_of_inventories` records any strictly positive treatment fraction there, regardless of host. |
| `eligible_pairs` | All eligible parcel/practice pairs, including zero occurrences. `fraction` records the occurrence in an inventory. A zero selection weight can prevent an eligible pair from being selected. |
| `practices` | Placement counts per inventory and the fraction of inventories containing the practice. |
| `features`, `feature_pairs` | Occurrence by feature and feature/practice for feature-backed strategies, including eligible features with zero installations. |

Repeated installations at a parcel/practice count once in its occurrence frequency but separately in placement counts and costs. A feature installation alone does not imply parcel treatment. Treatment occurrence is neither the fraction of parcel area treated nor a union of overlapping footprints. Frequencies describe simulated implementation under the strategy assumptions.

Export decoupled-run tables for a GIS join as follows, preserving parcel IDs as text when needed:

```python
import json
import pandas as pd

with open('report.json', encoding='utf-8') as stream:
    report = json.load(stream)
physical = report['strategies'][0]['implementation']
pd.DataFrame(physical['parcels']).to_csv('parcel_frequencies.csv', index=False)
pd.DataFrame(physical['eligible_pairs']).to_csv('practice_frequencies.csv', index=False)
```

Streaming schemas retain `host` and `treated` count/fraction fields, online moments and optional sampled quantiles. Spatial tables may be disabled; absence does not mean zero implementation. Decoupled quantiles use all retained observations. Compare counts and compatible quantities across workflows rather than assuming identical field layouts. See [physical and GIS inputs](standalone_generation.md).

### Budgets and cost effectiveness

`decisions` counts scientific evaluation records with equal weight across the complete balanced experiment. `joint_budget_targets` and `joint_budget_all_targets` count evaluations satisfying both the environmental and economic conditions. Unknown costs produce lower bounds from confirmed successes and upper bounds that additionally include otherwise successful outcomes with unknown affordability. These are missing-information bounds, not confidence intervals. Decoupled `implementation_budget` instead counts distinct physical inventories and can have a different denominator if only a subset was evaluated. Streaming rows do not expose that field.

Cost effectiveness divides cost by favorable paired change. Set `direction` to `increase` or `decrease`. Ratios require known cost and strictly positive benefit; counts of nonpositive benefits and unknown costs remain visible. Zero cost with positive benefit gives zero. The mean of individual ratios differs from the ratio of mean cost to mean benefit.

### Strategy trade-offs and formulation comparisons

`objectives` specifies environmental quantities to minimize or maximize, with cost always minimized. Comparisons use mean cost across distinct evaluated inventories and mean environmental response across the balanced grid. A strategy is nondominated when no other listed strategy is at least as good on all objectives and strictly better on one. Equal vectors do not dominate. This comparison requires at least two strategies, complete costs and explicit `scientific_comparability_confirmed: true`. The analyst must establish compatible forcing, model assumptions, economic definitions and sampled populations.

If any streaming run is included, objective vectors are rounded to 12 significant digits for dominance comparisons to avoid insignificant differences between online and array-based means. Optional `pareto_significant_digits` accepts 1–17; purely decoupled comparisons otherwise use exact comparisons. The report records this convention and retains unrounded means. It is not a scientific equivalence tolerance.

`decisions_by_parameter_set` contains conditional decision summaries. Sampled parameter values accompany them in `experiment.sampled_parameters` for decoupled rows and `sampled_parameters` for streaming rows. Inspect these alongside pooled summaries to assess whether conclusions persist across parameter assumptions. Formulation comparisons use separate evaluations of identical physical inventories with compatible responses.

For matched contrasts, `basin_bmp_sim.analysis.experiment_analysis.compare_matched_evaluations` accepts two lists of verified records and metric declarations parsed with `parse_metrics`. It checks matching metric definitions, experiment IDs, inventory hashes and seeds, then summarizes right-minus-left responses. The caller verifies manifests and result hashes and establishes meaningful scientific pairing. Different strategies generally produce different inventories; matching numeric IDs alone does not pair their implementations. Historical native annual artifacts use the [annual analysis tools](bundled_models/ensemble_analysis.md).

## Plot families and the plot index

Install `.[reporting]`, or `.[native]` for the bundled models and graphics. The plot index records SVG paths, families, titles, relevant metric/location/strategy information and the decision-report hash. Its `skipped` entries explain omitted plots, including constant retained distributions. A family also requires its configured inputs.

By default the report generates every applicable family. Select `plots.kinds`, `plots.metric` and `plots.location` in a study, or render a subset into a new directory:

```bash
basin-bmp-plot outputs/comparison/decision_report.json outputs/comparison/selected --metric TN_export --location outlet-A --kind distribution --kind variance
```

| Family | Information |
|---|---|
| `trajectory` | Requested attributed paths: signed cumulative change versus BMP count and known cumulative cost. |
| `budget` | Target attainment at the last affordable prefix for each predefined budget. Matching targets are compared across strategies. |
| `distribution` | Scenario, baseline and paired-change distributions with target thresholds. Small samples show observations/frequencies. |
| `envelope` | Median, 25–75% and 5–95% response bands at fixed count or cost grid points, in absolute or explicitly normalized units. |
| `threshold` | Attainment versus required percentage change from the paired baseline at selected budgets. |
| `heatmap` | Attainment across the full budget × percentage-threshold grid. |
| `variance` | Descriptive shares for inventory, parameter set, interaction and within-combination variation. |
| `conditional` | Target attainment by sampled parameter set. |
| `tradeoff` | Mean cost versus target attainment or objectives; objective plots mark strategies nondominated in the full objective space. |
| `effectiveness` | Mean cost per beneficial unit, conditional on known costs and positive benefit, with contributing counts. |

Streaming distributions require a positive `streaming.quantile_sample_size` before execution. Histograms record the sample count and whether it includes the full ensemble; target counts always use all evaluations. Decoupled distributions use retained evaluations. Percentile bands describe outcome variation, not confidence in an estimated mean.

## Attributed trajectories and budget curves

An evaluator may provide signed per-BMP impacts that sum to its overall paired change. The framework can accumulate these impacts and costs along the inventory's implementation order without rerunning the model. A prefix is the sum of contributions assigned to the first placements. Interactions, such as upstream treatment changing the load available to a wetland, mean a completed-inventory attribution can differ from an independent simulation of that partial inventory. The final point reconciles to the actual modeled result.

Generation order is a presentation order unless the study gives it an implementation meaning. Contributions can be adverse, so cumulative responses and prefix-attainment curves need not be monotonic. To simulate partial inventories independently, prepare valid subsets with consistent physical fields and landscape identity, then evaluate them under matched scientific conditions. This requires additional model runs.

Request attribution in the evaluation YAML:

```yaml
trajectory:
  budgets_usd: [0, 5000, 10000, 20000]
  sample_size: 20
```

Optional `budgets_usd` must be strictly increasing and nonnegative. Budgets require paired `change`/`scenario` targets or a response grid. Any configured targets must use paired `change` or `scenario` quantities. `sample_size` defaults to 20 and accepts 0–1000. Paths are selected by earliest evaluation IDs in lexicographic order; they are examples, not a random sample. Zero disables individual paths while retaining budget counters. Streaming keeps bounded samples; detailed retention or `streaming.detail_ids` retains individual impacts. Decoupled attributed records retain them with paired metrics.

At a budget, the affordable prefix stops immediately before the first unaffordable placement. The zero-BMP baseline is available before installation; zero-cost placements may be affordable at zero budget. If every placement fits, the endpoint uses the actual paired modeled outcome. Unknown costs yield conservative attainment bounds. These prefix curves differ from [joint affordability of complete inventories](uncertainty_analysis.md#ensemble-analysis-figure) and from separately generated budget-constrained strategies.

Models enable these calculations through the [optional attribution contract](model_integration.md#optional-individual-bmp-impacts). Models without attribution still support other applicable plot families.

## Normalized grids and ensemble envelopes

Predeclare `response_grids` within `trajectory` for count/budget comparisons and optional normalization. If a target is named, define it in the evaluation as a favorable, nonzero paired change:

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

Declare `direction` explicitly. Favorable change is positive, adverse change negative. Absolute response uses the declared unit. Percentage of baseline divides favorable change by each evaluation's **positive paired baseline**; percentage of target divides by the magnitude of the named fixed change target. Multiply either ratio by 100. Normalize before aggregation. Nonpositive baselines make percentage-of-baseline undefined while absolute and target-normalized values remain available.

Counts and thresholds must increase strictly. Thresholds require budgets and may be negative when deterioration is meaningful. A count point uses the first requested placements, or the full inventory if shorter; a budget point uses its affordable prefix. Any unknown implementation cost makes the affordable prefix unknown. Every evaluation contributes to each threshold's attained/unknown counts and lower/upper fractions. Undefined baselines and unknown costs enter those bounds. The calculation uses attributed responses without additional model runs.

`envelope_sample_size` defaults to 1,000 and accepts 1–10,000 complete grid vectors per metric/location. A deterministic hash-priority sample based on evaluation identity is independent of processing order and scientific RNG. Quantiles are exact when all evaluations fit and sample-based otherwise; valid and sampled denominators are recorded at each point. Threshold and heatmap counts use every evaluation independently of path/envelope sampling. Heatmaps show all configured budget–threshold cells; threshold curves show up to six budgets for legibility.
