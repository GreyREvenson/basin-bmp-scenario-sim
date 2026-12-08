# Ensemble analysis and interpretation

[Documentation index](index.md) | [Uncertainty experiments](uncertainty_experiments.md)

Use the results of a completed experiment to summarize scalar responses, paired changes and target attainment within each formulation. Decoupled evaluations retain individual response records. Streaming runs publish summaries and retain individual records according to the configured retention policy.

## Reading the ensemble analysis figure

The [experimental design](concepts.md#design-an-experiment-before-sampling) produces 96 evaluations of six physical inventories in a hypothetical watershed. The following worked example uses invented costs and nitrogen responses to illustrate four distinct summaries.

![Four panels show the six inventory costs, nitrogen reductions in four strategy–formulation groups, response replicates for one fixed inventory and parameter set at a time, and target attainment as a function of whole-inventory budget.](figures/ensemble-analysis.svg)

*Figure 2. Ensemble analysis of BMP strategies in a hypothetical watershed.*

- **A. Inventory cost.** A placement carries its cost into every subsequent evaluation. The figure shows one total cost for each of the six physical inventories. Mixed-practice inventory I2 costs $60,000 regardless of which model evaluates it.
- **B. Outlet response.** Each mark represents one evaluation. Annual nitrogen reduction is `100 × (baseline − scenario) / baseline` for a positive paired baseline under the same modeled forcing. Within each strategy and formulation there are 24 responses, eight per physical inventory. The reference line marks a reduction of at least 10%.
- **C. Conditional variability.** For mixed-practice inventory I2, four of four replicates under statistical parameter set A1 reach the threshold. Under A2, two of four do. The spread within a row comes from response draws at fixed inputs. With four replicates per set, the difference in observed fractions is itself subject to sampling variability.
- **D. Joint target and budget attainment.** At each budget, the numerator counts evaluations that meet the nitrogen target and whose entire inventory is affordable. The denominator includes all 24 evaluations in the strategy–formulation group. At $60,000 the statistical model gives 11/24 for mixed practices and 7/24 for cover crops. PLET/RUSLE gives 7/24 for mixed practices and 10/24 for cover crops. The ordering changes when the same physical inventories are evaluated under different assumptions.

The example weights inventories and parameter sets equally within each formulation. Report the formulation-specific results separately unless the study supplies model weights. To examine how inventory, parameter choice, their interaction and within-combination variability contribute to the observed spread, use the [finite-grid variance partition](uncertainty_experiments.md#interpret-the-outputs).

An [explicitly specified inventory](concepts.md#voluntary-implementation-and-fixed-plans) can supply a benchmark. Its replicates describe target attainment conditional on implementing those placements. Keep it separate when counting draws from a voluntary-adoption strategy. For the distinct calculation that credits the first placements affordable in implementation order, see [attributed trajectories](graphical_reporting.md#attributed-cumulative-implementation-response-trajectories).

## Interpret outcomes

For each metric/location and quantity (scenario, baseline and signed change when paired), ordinary summaries report count, mean, sample standard deviation and empirical 5th, 50th and 95th percentiles. Change is scenario minus baseline. Do not compare values with incompatible units or spatial/temporal supports, or sum spatial responses without a scientifically appropriate aggregation rule.

For implementation and costs, use BMP count and total cost summaries; missing costs are unknown rather than zero, and cost statistics apply only to known values. In repeated experiments, inventory counts and costs are counted once per physical inventory, not once per scientific evaluation. To study adoption or location patterns, aggregate the ordered placement records by host ID and practice ID and join to the source landscape. These analyses describe simulated implementation, not observed adoption rates.

## Targets and comparisons

An evaluation configuration may specify named targets with `metric`, `location`, `quantity`, inclusive `operator` and `threshold`. The summary reports empirical attainment fractions. In crossed experiments it additionally reports fractions conditional on each epistemic parameter set. Select thresholds in the metric's declared units; explicitly choose the favorable direction. A pooled fraction may obscure substantial variation among plausible parameterizations.

For example, suppose annual nitrogen export falls from 120 to 100 kg/yr at an outlet. The signed `change` is −20 kg/yr, so a target of `change <= -20` is attained exactly. With `direction: decrease`, cost effectiveness uses 20 kg/yr as the beneficial change. If the implementation cost is unknown, the evaluation still counts toward the nitrogen target. It contributes only to the upper bound for meeting the target within budget, and it contributes no cost-per-unit ratio. Streaming and retained-record analyses use these same rules.

For matched structural comparisons, the Python function `analysis.experiment_analysis.compare_matched_evaluations` checks compatible metric definitions, IDs, inventory hashes and seeds and summarizes right-minus-left differences. The analyst must also verify run manifests and ensure actual paired scientific conditions. Different strategies generally produce different inventories, so compare distributions rather than pretending inventory IDs imply matching implementations.

## Analyze completed runs

Use `basin-bmp-report outputs/study` for a completed study, or the [lower-level analyzer](advanced_commands.md#analysis-and-figures) for explicitly selected existing runs. The analyzer reads completed, hash-verified decoupled inventories/evaluations or streaming summaries (including summary-only runs). It does not rerun a scientific model or import native scientific dependencies. Paths in the YAML are relative to the YAML file; the report must be a new file outside the input directories. It works with inline and GeoPackage-backed strategies, using their saved resolved physical inputs rather than reopening the original landscape.

For a physical-only analysis, specify `schema_version: 1` and `strategies` containing one or more `{name, inventory_dir}` mappings. An optional `budget_usd` can also be used without scientific evaluation. For environmental outcomes, add `evaluation_dir` to each strategy:

```yaml
schema_version: 1
strategies:
  - name: cover_crop_strategy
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

The metric names and locations above are illustrative; use the exact declarations in your completed evaluation runs. All evaluated strategies must have matching metric declarations, including units and supports. For decoupled runs, targets, cost effectiveness and objectives are optional report settings and need not have been declared during evaluation. Streaming runs have the additional restrictions below. Costs must use comparable dollar bases and accounting periods. The budget is an analysis threshold, not a new implementation constraint; it does not modify an inventory.

### Compare completed streaming runs

A strategy entry can instead specify `{name, stream_dir}`. Use a new report path and the same target definitions, budget and cost-effectiveness setting as the completed streaming run. This requirement applies even in compact or detailed retention mode: the command reads the published summary rather than recalculating decisions from a possibly incomplete set of retained records. New environmental objectives for mean-based Pareto analysis may use any declared metric/quantity. Streaming and decoupled runs can be listed together; ensure their evaluated populations and scientific assumptions are comparable. The command verifies the database, summary, configuration snapshots and checkpoint identity without loading individual streaming records. It does not require the original model or GeoPackage files to be present.

Streaming rows expose `evaluated_implementation`, not `implementation` (unselected inventories may never have been generated). They preserve the streaming summary's spatial field names (`host` and `treated` with count/fraction), online moments, optional pooled quantiles, conditional summaries and finite-grid variance decomposition. Decoupled rows have their original schema and exact empirical quantiles. Spatial counters may have been disabled in streaming; missing spatial tables do not imply zero implementation. Cost-effectiveness summaries also differ in their available distribution statistics. Compare counts and compatible quantities, not the presence of particular summary fields.

For a runnable example, see the [East Fork water-quality tutorial](../examples/east_fork/readme.md#streaming-and-comparing-management-strategies).

### Physical implementation and GIS

`implementation` uses all generated inventories, including empty inventories. `evaluated_implementation` uses only the distinct physical inventories actually evaluated. Each includes cost and BMP-count statistics, stop reasons, and three spatial/practice tables:

- `parcels`: every declared parcel, including those with zero placements; `host_fraction` is the fraction of inventories containing any BMP hosted there. `treated_fraction_of_inventories` is the fraction containing any strictly positive treatment fraction on that parcel, regardless of host.
- `eligible_pairs`: every declared eligible parcel/practice pair, including zero observed occurrences. `fraction` is the fraction of inventories containing that pair; a zero selection weight can still make an eligible pair unselectable.
- `practices`: the distribution of counts of individual placements per inventory and the fraction of inventories with at least one placement of that practice.

For feature-backed strategies, `features` and `feature_pairs` summarize occurrence by feature and feature/practice respectively, including eligible features with zero installations. Multiple installations at the same parcel/CPS count once in its occurrence frequency, but every physical installation contributes to the practice placement-count distribution and costs. Feature installations alone do not imply parcel treatment.

The treatment occurrence probability is not the fraction of a parcel's area treated, a union of overlapping BMP footprints, or a modeled pollutant reduction. These are empirical frequencies conditional on the specified strategy, not independently calibrated adoption probabilities. The rows can be exported for a GIS join, for example:

```python
import json
import pandas as pd

with open('report.json', encoding='utf-8') as stream:
    report = json.load(stream)
physical = report['strategies'][0]['implementation']
pd.DataFrame(physical['parcels']).to_csv('parcel_frequencies.csv', index=False)
pd.DataFrame(physical['eligible_pairs']).to_csv('practice_frequencies.csv', index=False)
```

Join by the preserved parcel ID, reading it as text when necessary. See [GIS workflow](gis_workflow.md) for the underlying physical data.

### Budget, environmental targets and cost effectiveness

`decisions` describes the scientific evaluation records, with equal weight for each complete balanced experimental cell/repetition. Individual targets and the intersection of all targets are reported. If a budget is supplied, `joint_budget_targets` and `joint_budget_all_targets` count evaluations that satisfy both the economic and environmental criteria. Unknown cost is not zero: the lower bound counts only confirmed successes, and the upper bound also counts otherwise successful outcomes with unknown budget status. These are bounds due to missing information, not confidence intervals. `implementation_budget` uses all distinct physical inventories; scientific decisions use the evaluated subset and may have a different denominator.

Cost effectiveness is cost divided by favorable paired change, in USD per unit of environmental benefit. Choose `increase` or `decrease` explicitly. Only evaluations with known cost and strictly positive benefit have a defined ratio; counts of nonpositive benefits and unknown costs are reported, so a favorable ratio distribution cannot hide failures. A zero cost with positive benefit gives a zero ratio. The arithmetic mean of these ratios is not the ratio of mean cost to mean benefit. Compare economic time horizons and cost categories before interpreting the result.

### Strategy trade-offs and robustness

`objectives` optionally defines several environmental quantities to minimize or maximize, with cost always minimized. Each objective declares `metric`, `location`, `quantity`, and `direction`. The report compares the mean cost across distinct evaluated inventories and the mean environmental response across the balanced evaluation grid. A strategy is nondominated if no other listed strategy is at least as good on every objective and strictly better on at least one. Equal vectors do not dominate. Online and array-based means can differ in their last floating-point bits; when any streaming run is included, objective vectors are rounded to 12 significant digits for the Pareto calculation only, unless `pareto_significant_digits` (1–17) is explicitly supplied. Pure decoupled comparisons retain exact comparison by default. The report records the precision and preserves unrounded means. This is a numerical comparison convention, not a scientific equivalence threshold. The Pareto report requires at least two strategies, complete known costs and explicit `scientific_comparability_confirmed: true`. This assertion is the analyst's responsibility: matching names, units and supports alone do not establish comparable model assumptions, forcing, costs or sampled inventory populations.

Conditional decision summaries for each epistemic parameter set appear in `decisions_by_parameter_set`, accompanied by the sampled parameters. Compare the conditional target and cost-effectiveness distributions to assess robustness rather than relying on one pooled value. To explore structural uncertainty, evaluate the same inventories with alternative models, then analyze the resulting directories side by side. Comparisons are descriptive, never implicitly paired by IDs. The existing matched structural-comparison function remains available when the analyst establishes meaningful pairing. No ranking across incomparable models, optimization, population sensitivity attribution or dependence-aware confidence intervals are implied.

The analysis command verifies the recorded inventory hashes, evaluation configuration and result hashes, complete experimental grid, inventory linkage, physical counts/costs, metric schema and paired changes. It records the consumed manifest hashes. These checks establish consistency of completed run artifacts; scientific validity and protection against deliberate tampering require separate evidence and controls. Decoupled analysis retains inventory and scalar response records in memory; streamed comparison uses only the bounded published summaries and metadata. For specialized coupled annual analysis, see [coupled annual analysis tools](bundled_models/ensemble_analysis.md).

## Uncertainty versus statistical precision

Crossed and repeated evaluation experiments report a descriptive finite-grid variance partition: between parameter sets, between inventories, their interaction and within-combination variation. See the [equations and limitations](uncertainty_experiments.md#interpret-the-outputs). These terms are not automatically aleatory or epistemic population variance components. Repeated observations with shared parameters or inventories are dependent. Do not calculate an independent-draw confidence interval from their pooled count. Quantiles and empirical attainment fractions are conditional on the chosen model and experiment; increasing ensemble size improves sampling precision, not necessarily scientific knowledge.

The [streaming workflow](streaming_execution.md) computes predefined decisions and online statistics without retaining all records. Compare compatible streaming summaries directly or use retained-record iterators for custom post hoc analysis.

## Graphical reporting

See [graphical reporting and optional BMP-level attribution](graphical_reporting.md) for the reporting CLI, cumulative implementation-response trajectories, and their assumptions. Attributed prefix changes are not necessarily independently simulated partial-inventory responses.
