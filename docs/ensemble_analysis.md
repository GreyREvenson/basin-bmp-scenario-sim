# Ensemble analysis and environmental decision support

[Documentation index](index.md) | [Uncertainty experiments](uncertainty_experiments.md)

The independent evaluator produces `summary.json` and individual response records. The original water-quality use case compares expected and uncertain pollutant loads and load changes across BMP implementation strategies, including the fraction of simulations achieving a load target. Metrics can represent any declared scalar environmental outcome, so the same interpretation extends to other management objectives. The framework validates the numeric contract, not whether a metric is scientifically defensible or whether higher values are desirable.

## Interpret outcomes

For each metric/location and quantity (scenario, baseline and signed change when paired), ordinary summaries report count, mean, sample standard deviation and empirical 5th, 50th and 95th percentiles. Change is scenario minus baseline. Do not compare values with incompatible units or spatial/temporal supports, or sum spatial responses without a scientifically appropriate aggregation rule.

For implementation and costs, use BMP count and total cost summaries; missing costs are unknown rather than zero, and cost statistics apply only to known values. In repeated experiments, inventory counts and costs are counted once per physical inventory, not once per scientific evaluation. To study adoption or location patterns, aggregate the ordered placement records by host ID and practice ID and join to the source landscape. These analyses describe simulated implementation, not observed adoption rates.

## Targets and comparisons

An evaluation configuration may specify named targets with `metric`, `location`, `quantity`, inclusive `operator` and `threshold`. The summary reports empirical attainment fractions. In crossed experiments it additionally reports fractions conditional on each epistemic parameter set. Select thresholds in the metric's declared units; explicitly choose the favorable direction. A pooled fraction may obscure substantial variation among plausible parameterizations.

For matched structural comparisons, the Python function `analysis.uncertainty_experiment.compare_matched_evaluations` checks compatible metric definitions, IDs, inventory hashes and seeds and summarizes right-minus-left differences. The analyst must also verify run manifests and ensure actual paired scientific conditions. Different strategies generally produce different inventories, so compare distributions rather than pretending inventory IDs imply matching implementations.

For joint cost/outcome trade-offs, retain individual result records and compute decision-specific quantities using compatible costs and metrics. The generic workflow does not currently supply a general cost-effectiveness optimizer, Pareto CLI or strategy-comparison CLI. The [coupled annual analysis tools](bundled_models/ensemble_analysis.md) provide more specialized pollutant-specific decision support with a different result schema.

## Uncertainty versus statistical precision

Crossed and repeated evaluation experiments report a descriptive finite-grid variance partition: between parameter sets, between inventories, their interaction and within-combination variation. See the [equations and limitations](uncertainty_experiments.md#interpret-the-outputs). These terms are not automatically aleatory or epistemic population variance components. Repeated observations with shared parameters or inventories are dependent. Do not calculate an independent-draw confidence interval from their pooled count. Quantiles and empirical attainment fractions are conditional on the chosen model and experiment; increasing ensemble size improves sampling precision, not necessarily scientific knowledge.
