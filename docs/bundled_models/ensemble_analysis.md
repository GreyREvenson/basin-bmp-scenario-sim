# Historical annual ensemble analysis

[Repository guide](../../readme.md) | [Annual execution and migration](annual_execution.md) | [Current ensemble analysis](../ensemble_analysis.md)

These offline tools read completed **annual ensemble result schema 2** JSON
files from the retired selected-backend producer. New studies use
`basin-bmp-run` and `basin-bmp-report`. Historical analysis preserves access to
saved scientific work without executing a model. Its input format is separate
from native annual Parquet output and current generic evaluation records.

Outcomes are signed annual delivered mass reductions in kg, implementation
costs in USD and threshold-attainment fractions. Negative removal represents
a load increase. Costs are total implementation costs, so USD per positive
annual kg removed is a proxy with no annualization or discounting. Thresholds
express modeled reductions relative to their original baseline. Interpretation
requires the original scientific scope, units, forcing and cost conventions.

## Target attainment and budgets

The following `decision_support.json` defines an illustrative target and budget.

```json
{
  "schema_version": 1,
  "targets": [
    {
      "name": "Outlet 1 TN reduction",
      "pollutant": "TN",
      "outlet_oid": "outlet-1",
      "minimum_removed_mass_kg": 1000.0
    }
  ],
  "budget_usd": 100000.0
}
```

Use exact, case-sensitive pollutant and outlet IDs from the result's
`index_manifest`. Target names must be unique, with at least one target.
Thresholds and optional budget must be finite and nonnegative. Omitting the
budget omits budget-based statistics. Unknown fields and invalid types fail
validation.

```bash
python -m basin_bmp_sim.analysis.annual.ensemble_analysis ensemble.json decision_support.json analysis.json
```

The schema-1 analysis report records source SHA-256, backend, seeds, indices,
scenario counts, costs and target summaries.

| Quantity | Definition |
|---|---|
| Attainment | Fraction with signed removal `>= minimum_removed_mass_kg`. Equality counts. |
| Signed removal distribution | Mean, population standard deviation, extrema and linearly interpolated p05/median/p95. |
| Cost effectiveness | Ratios for strictly positive removal, with valid/undefined counts and `null` when none qualifies. |
| Within budget | Fraction with total cost `<= budget_usd`. |
| Attainment within budget | Joint target-and-budget fraction using all realizations as denominator. |
| Conditional attainment | Target fraction among within-budget realizations, or `null` if there are none. |
| Joint targets | Fraction meeting every specified target in the same realization, optionally also within budget. |

All unconditional fractions retain zero-BMP realizations, negative removals
and zero costs. Wilson 95% intervals describe finite-sample Monte Carlo
precision under independent-realization assumptions. They do not characterize
omitted scientific uncertainty. Compare separately analyzed model results only
when their declared metrics and scientific meanings support the comparison.

## Strategy comparison

Create `strategies.json` using paths relative to that configuration file.

```json
{
  "schema_version": 1,
  "primary_target": "Outlet 1 TN reduction",
  "comparison_mode": "descriptive",
  "strategies": [
    {"name": "Strategy A", "ensemble_result": "results/a.json"},
    {"name": "Strategy B", "ensemble_result": "results/b.json"}
  ]
}
```

```bash
python -m basin_bmp_sim.analysis.annual.ensemble_comparison strategies.json decision_support.json comparison.json --charts-dir comparison_charts
```

Default `descriptive` mode requires identical ordered pollutant and outlet
names. It permits different backend types and parcel manifests and presents
results side by side. Scientific interpretation must establish whether the
watershed, constituents, baseline, forcing and uncertainty assumptions correspond.

To enable Pareto summaries, set `comparison_mode` to `comparable` and add
`scientific_comparability_confirmed: true` and a nonempty `scientific_model_id`.
This requires an analyst-reviewed common model, domain, forcing, outcomes and
cost conventions. Software additionally requires identical backend types and
complete ordered manifests, including parcel, pollutant, outlet, pathway and
BMP identities. The model ID documents the analyst's assertion.

Comparable mode reports non-dominated strategies for mean cost against mean
signed removal and against empirical target-attainment probability. Domination
requires no greater cost, at least as good performance and one strict
improvement. Exact ties remain non-dominated. These summarize estimated strategy
means, without uncertainty-adjusted optimization or significance testing.
Different realization counts are allowed and use their own denominators.
Shared seeds alone do not establish pairing.

Optional `cost_vs_reduction.svg` plots mean cost and mean signed removal, with
Pareto highlights in comparable mode. `attainment_curves.svg` plots empirical
fractions meeting successive reduction thresholds. It samples 121 display
thresholds, while JSON retains exact configured-target fractions. Reports
include the target, budget, conditional and joint outcomes from single-ensemble
analysis with their Monte Carlo precision intervals.

## Uncertainty in strategy differences

The strategy-uncertainty tool requires comparable mode and an explicitly
confirmed independent or paired sampling design, with at least two realizations
per strategy. An independent
`uncertainty.json` can use the following settings.

```json
{
  "schema_version": 1,
  "sampling_design": "independent",
  "sampling_design_confirmed": true,
  "n_bootstrap": 2000,
  "confidence_level": 0.95,
  "random_seed": 91
}
```

For paired analysis, change `sampling_design` to `paired` and add a nonempty
`pairing_id` documenting the verified common-random-number design.

| Design | Resampling and requirements |
|---|---|
| Independent | Resample realizations independently within strategies. Counts may differ, with at least two per strategy. Overlapping worker seeds are rejected. |
| Paired | Resample the same indices across strategies. Counts, ordered scenario IDs and worker seeds must match. |

Different seeds alone cannot verify independence. Matching seeds alone cannot
verify paired forcing because placement, recovery and cost draws can branch
differently. Verify and document the scientific sampling design. Overlapping
seeds without verified alignment require redesigned or independently generated
ensembles before either inference is supported.

```bash
python -m basin_bmp_sim.analysis.annual.strategy_uncertainty strategies.json decision_support.json uncertainty.json uncertainty_result.json --chart uncertainty_intervals.svg
```

`n_bootstrap` accepts 200–50,000 with default 2,000. Confidence level is in
`[0.5, 1)` with default 0.95, and the seed is an unsigned 64-bit integer,
default 0. The optional chart shows B-minus-A differences in mean signed
removal for the primary target and supports at most 60 strategy pairs.

The report distinguishes three quantities.

- `difference_b_minus_a` uses the original observed arrays.
- `bootstrap_percentile_interval` describes resampled differences in summary
  statistics. `bootstrap_fraction_favoring_b_with_half_ties` measures how often
  the bootstrap summary favors B, giving ties half credit.
- Single-realization winning fractions compare all cross-product draws under
  independence or only matched pairs under pairing, again with half credit
  for ties. They describe empirical one-draw comparisons.

These fractions are conditional summaries of the supplied ensemble design.
They are not Bayesian probabilities of a strategy being preferable. Intervals
have no multiplicity adjustment. Small samples, skew, rare events and
probabilities near zero or one can give poor percentile-bootstrap coverage.
Clustered/block resampling, importance weighting, BCa intervals and formal
hypothesis testing are outside this tool's scope. Source hashes, sampling
declarations, pairing ID and bootstrap settings remain in the report.

## Realization-aligned sensitivity

Sensitivity uses a trace of values actually recorded during each realization.
The trace must contain every scenario in its original order, with matching
`scenario_id` and `worker_seed`. This abbreviated structure illustrates
`input_trace.json`, with identity and values to be replaced from the saved run.

```json
{
  "schema_version": 1,
  "sampling_design": "independent",
  "sampling_design_confirmed": true,
  "trace_provenance": "Versioned sampling script, source commit and variable definitions",
  "features": [
    {"name": "precipitation_multiplier", "units": "1", "role": "sampled_input"},
    {"name": "bmp_count", "units": "count", "role": "realized_diagnostic"}
  ],
  "realizations": [
    {"scenario_id": 100, "worker_seed": 123, "values": [0.9, 4]},
    {"scenario_id": 101, "worker_seed": 456, "values": [1.1, 6]}
  ]
}
```

Actual analysis requires at least four realizations and explicitly confirmed
independence. Dependent or weighted samples need other methods. Features require
unique names, explicit units/roles and finite numeric values. Validation checks
identity, order, types and ensemble integrity. Trace provenance still depends
on the analyst's record of which values entered the scientific model.

A `sampled_input` describes a recorded driver. A `realized_diagnostic` can be a
BMP count or derived treatment quantity, whose association cannot be read as a
parameter intervention. Using cost or removal as an input predictor of itself
would be circular. Unsaved scientific draws cannot be inferred from outcome
summaries.

Create `sensitivity.json` with these settings.

```json
{
  "schema_version": 1,
  "n_bootstrap": 1000,
  "confidence_level": 0.95,
  "random_seed": 17,
  "primary_target": "Outlet 1 TN reduction"
}
```

```bash
python -m basin_bmp_sim.analysis.annual.input_sensitivity ensemble.json input_trace.json decision_support.json sensitivity.json sensitivity_result.json --chart sensitivity.svg
```

The analysis reports Spearman rank associations with signed annual removal,
cost, binary target attainment and all-target attainment. Budget is not used as
a predictor. Each bootstrap resamples aligned feature/outcome rows. Fewer than
95% defined resamples yields a `null` interval with valid/undefined counts.
Correlations describe associations rather than variance shares or causal effects.

`n_bootstrap` accepts 200–5,000 with default 400. Confidence level and seed follow
the ranges above. `primary_target` defaults to the first named target. JSON
supports at most 100 features and the optional primary-target chart supports
40. Small samples, rare binary events and many candidate features limit
interpretability, and there is no multiplicity adjustment. Reports preserve
trace and ensemble hashes, roles, units, provenance and calculation settings.

## Export recorded BMP traces and ledgers

The replay exporter extracts actual values embedded in `AnnualReplayRecord`
definitions from a completed result-v2 ensemble. It executes no model and makes
no draws. Its two outputs serve different purposes.

| Artifact | Content |
|---|---|
| Summary trace | One aligned row per realization, using the sensitivity trace schema. All features have role `realized_diagnostic`. |
| Optional ledger | Recorded placements, designs, treatments, efficiencies, failures, recovery and costs, with complete manifest and source digest. |

Summary features include BMP and failure counts, CPS-specific counts, summed
physical design area and treatment fractions, recovery gains and signed
pollutant/pathway efficiencies. Fractions sum across placements, so the same
parcel can contribute more than once. Efficiencies are recorded draws rather
than achieved watershed effectiveness. Zero for an unselected practice means
there was no realized draw. Aggregation depends on selected BMPs, which is why
these features are diagnostics even when their components were sampled.

Costs remain in the audit ledger. Cost and outlet removal are excluded as
predictor features for those same outcomes. The exporter does not recover
unsaved baseline hydrology, concentrations, erosion, excretion or statistical
load draws. Formal variance attribution requires an appropriate experimental
design and recorded scoped inputs beyond this replay extraction.

```bash
python -m basin_bmp_sim.analysis.annual.realization_trace ensemble.json bmp_trace.json --ledger bmp_ledger.json
python -m basin_bmp_sim.analysis.annual.input_sensitivity ensemble.json bmp_trace.json decision_support.json sensitivity.json bmp_associations.json
```

The historical native backend's independent worker-seed design supplies the
exporter's independence declaration. An external backend additionally requires
`--confirm-external-independent-draws`, an analyst attestation about its own
sampling. The assertion is recorded in provenance. A CPS × pollutant × pathway
domain producing more than 100 trace features is rejected.

## Input integrity and reproducibility

All these commands require a complete, internally consistent source ensemble.
Validation checks ordered indices, scenario IDs, deterministic historical seed
schedule, nonnegative finite costs, array dimensions and agreement of original
scenario records with compact summaries. Partial checkpoints are unsupported.
The tools load completed JSON into RAM.

Inputs remain read-only, output destinations must differ from inputs and
configurations, and exact source SHA-256 digests are retained. Reports and
optional SVGs are each published by same-directory atomic replacement.
A failure publishing a later file can leave earlier files updated. Fixed inputs
and settings reproduce reports and charts, including bootstrap outputs when
the bootstrap seed is fixed.

Run any module with `--help` for positional arguments and optional output flags.
Use [development](../development.md) for verification commands and
[annual execution](annual_execution.md) for native replay and source migration.
