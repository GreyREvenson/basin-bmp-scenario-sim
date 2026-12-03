# Coupled annual ensemble analysis and decision support

[Documentation index](../index.md) | [Backend/BMI guide](backend_bmi.md)

For standalone inventories evaluated independently, see the [generic metric summary workflow](../inventory_evaluation.md). The tools below consume completed **selected-backend ensemble result schema 2**
(v2/v3 selection). They do not run science or read native Parquet outputs.
They quantify annual signed delivered mass changes (kg), implementation cost
(USD), and threshold attainment conditional on model assumptions. A removal
target is not an absolute water-quality standard. Bootstrap and Wilson
intervals quantify Monte Carlo sampling precision under the declared design,
not structural uncertainty or environmental prediction intervals. Keep output
paths distinct from scientific inputs and retain the original result files.

## Target attainment and budget analysis

### Configuration and usage

Create `decision_support.json`:

```json
{
  "schema_version": 1,
  "targets": [
    {
      "name": "Outlet 1 total phosphorus reduction",
      "pollutant": "TP",
      "outlet_oid": "outlet-1",
      "minimum_removed_mass_kg": 500.0
    },
    {
      "name": "Outlet 1 total nitrogen reduction",
      "pollutant": "TN",
      "outlet_oid": "outlet-1",
      "minimum_removed_mass_kg": 1000.0
    }
  ],
  "budget_usd": 100000.0
}
```

**Replace** `TP`, `TN` and `outlet-1` with exact strings from your
ensemble's `index_manifest.pollutants` and `index_manifest.outlet_oids`.
These IDs are case-sensitive and validated. `targets` must be nonempty,
with unique names and nonnegative finite `minimum_removed_mass_kg`; unknown
fields and wrong JSON types are rejected. `budget_usd` is optional, finite,
and nonnegative. Omitting it removes budget-based statistics rather than
assuming zero cost.

#### Analyze an ensemble already on disk (no model rerun)

```bash
python -m basin_bmp_sim.analysis.ensemble_analysis outputs/ensemble.json decision_support.json outputs/decision_support.json
```

#### Generate an ensemble and analysis together

With an existing selected-backend `--backend-selection` (schema v2/v3):

```bash
basin-bmp-sim \
  --backend-selection ensemble_selection.json \
  --coupled-result outputs/ensemble.json \
  --analysis-config decision_support.json \
  --analysis-result outputs/decision_support.json
```

The two analysis arguments are both required when either is supplied, and
are rejected for single-scenario backend selections or for native YAML runs.
The configuration is validated *before* ensemble execution. The scientific
ensemble is published normally, then the separate analysis is computed and
published. If analysis fails after a successful simulation, the ensemble
result is still valid and preserved; there is **no atomic two-file
transaction**. Use the post-processing command to fix/retry analysis without
rerunning science. Resume directories and replay definitions are read-only to
this analyzer.

### Result schema and definitions

Analysis JSON is **schema version 1**, separate from the unchanged ensemble
result schema v2. It records a SHA-256 digest of the exact input ensemble
file; backend, seeds and index manifest; scenario count; distribution of
implementation costs; optional budget outcomes; outcomes for each target;
and the joint probability of attaining *all* targets.

- `attainment`: number and fraction satisfying `removed_kg >= target_kg`,
  with a Wilson 95% finite-sample Monte Carlo interval.
- `signed_removed_mass_kg`: across-scenario mean, population standard
  deviation, extrema and p05/median/p95. **Negative values are retained.**
- `cost_effectiveness`: ratio summaries only for strictly positive removal,
  with counts of valid and undefined observations. It can be `null` when
  *no* scenario has a positive removal.
- `within_budget` (optional): fraction with total implementation cost
  `<= budget_usd`, inclusive of equality.
- `attainment_within_budget` (optional): joint fraction satisfying a target
  **and** the budget, with the original all-scenario denominator.
- `conditional_attainment_given_within_budget` (optional): fraction satisfying
  target **among** within-budget scenarios; `null` when none qualifies.
- `joint_all_targets`: fraction satisfying every specified target in the
  *same realization*; optional `all_targets_within_budget` evaluates all
  targets *and* the budget jointly.

Percentiles use NumPy's linear interpolation and population standard
deviation, matching the ensemble aggregate convention. All event
probabilities use the full realization count, including scenarios with no
BMPs, negative pollutant removal, and costs of zero. A target meeting the
threshold *exactly* counts as attained.

The analysis requires a complete selected-backend result with the original
per-scenario records present, and validates ordered pollutant/outlet IDs,
scenario IDs, the deterministic seed schedule, nonnegative finite costs,
outlet array dimensions and consistency of original scenario results with
compact summaries. It refuses a destination path equal to the ensemble's
source and writes the analysis JSON atomically by same-directory replacement.
This implementation loads the completed JSON into RAM; it does not analyze
partially written checkpoint directories or implement streaming aggregation.

### Comparing different backends

The same `decision_support.json` can be applied separately to native and
external ensembles **only when the declared pollutant/outlet identities and
units correspond**. Differences in reported probabilities are conditional on
models that may have different baseline definitions, structural biases,
uncertainties and scientific scopes. The software does not treat these as
paired, calibrated or interchangeable scientific results, and does not rank
unvalidated backends.

## Compare strategies

### Example

First, use the same target definitions for all strategies
(`decision_support.json`):

```json
{
  "schema_version": 1,
  "targets": [
    {
      "name": "Outlet 1 TP",
      "pollutant": "TP",
      "outlet_oid": "outlet-1",
      "minimum_removed_mass_kg": 500.0
    }
  ],
  "budget_usd": 100000.0
}
```

Then create `strategies.json`. Paths to ensembles resolve **relative to the
comparison configuration file**:

```json
{
  "schema_version": 1,
  "primary_target": "Outlet 1 TP",
  "comparison_mode": "descriptive",
  "strategies": [
    {"name": "Current strategy", "ensemble_result": "results/current.json"},
    {"name": "Riparian BMP strategy", "ensemble_result": "results/riparian.json"},
    {"name": "Wetland strategy", "ensemble_result": "results/wetlands.json"}
  ]
}
```

Run **without rerunning scientific simulations**:

```bash
python -m basin_bmp_sim.analysis.ensemble_comparison \
    strategies.json \
    decision_support.json \
    outputs/strategy_comparison.json \
    --charts-dir outputs/charts
```

The optional `--charts-dir` creates:

- `cost_vs_reduction.svg`: one marker per strategy; X = mean implementation
  cost (USD), Y = mean signed annual mass removed (kg) for `primary_target`.
  The dashed line marks the target mass; a black ring highlights Pareto-efficient
  points **only** when comparable mode has been explicitly enabled.
- `attainment_curves.svg`: empirical *fraction of realizations meeting or
  exceeding* each annual mass-reduction threshold for `primary_target`.
  The dashed line marks the configured target. Rendering samples 121
  thresholds across the observed data range; the exact target probabilities
  are retained in the JSON report.

The report contains input-file SHA-256 hashes, per-strategy costs, budgets,
per-target means and empirical probabilities, Wilson 95% **Monte Carlo
sampling-precision** intervals, conditional/within-budget outcomes, and joint
target attainment. It preserves signed negative reductions and the target-attainment
null/undefined convention for USD/kg with zero or negative annual removal.

### Cross-model comparison vs Pareto eligibility

**Default mode is `descriptive`.** It checks that all ensembles use identical
ordered pollutant and outlet names, then presents each strategy's results
alongside the others. It permits native and external backends, and different
parcel-domain manifests; these are *descriptive contrasts only*. It **does
not** produce frontiers, rankings, or claims about scientific equivalence.
Matching name strings alone are not proof that models represent the same
watershed, outlets, nutrient constituents, baselines, forcing or uncertainty.

An analyst who has **independently verified** that two or more runs share the
same scientific model, domain, forcing and outcome definitions, and differ
only in meaningful management strategies, may opt into Pareto analysis:

```json
{
  "schema_version": 1,
  "primary_target": "Outlet 1 TP",
  "comparison_mode": "comparable",
  "scientific_comparability_confirmed": true,
  "scientific_model_id": "validated-annual-model-v1",
  "strategies": [
    {"name": "Current strategy", "ensemble_result": "results/current.json"},
    {"name": "Wetland strategy", "ensemble_result": "results/wetlands.json"}
  ]
}
```

`comparable` mode *also* requires identical `backend` values and an identical
**complete** BMI index manifest, including ordered parcel IDs, pollutants,
outlets, pathways, and supported BMP identities. A model ID is an
**analyst-provided assertion**, not a verified model/version fingerprint.
No software check establishes scientific equivalence across external backends;
frontiers are deliberately refused for mixed backend types or different
manifests.

For each target, the report gives two non-dominated sets of **strategy means**:

- **Mean implementation cost vs mean signed annual mass removed**, minimizing
  cost and maximizing annual mass reduction.
- **Mean implementation cost vs empirical target-attainment probability**,
  minimizing cost and maximizing probability.

A strategy is dominated only if another strategy costs **no more** and
performs **at least as well**, with at least one strict improvement. Exact
ties are both non-dominated. These are *descriptive* frontiers of estimated
means, **not** robust/uncertainty-aware Pareto optimization or significance
tests. No confidence intervals for *differences between strategies* are
calculated. There is no automatic matching/paired inference, **even when two
ensembles happen to share worker seeds**. Differences in scenario count are
allowed; each strategy's probability uses its own denominator.

### Scientific caveats

- All mass quantities are **signed annual outlet mass removed (kg)**, not
  absolute loads, concentrations, compliance with water-quality standards,
  or a multi-year time series.
- Costs are **total BMP implementation USD**, not annualized or discounted
  lifecycle costs; USD per positive annual kg removed is a proxy.
- Attainment probability is conditional on the model, scientific assumptions,
  input data, and uncertainty distributions, not a regulatory guarantee.
- Wilson intervals represent only finite-sample Monte Carlo precision under
  independent realization assumptions; they do not capture structural model
  error or imply statistically significant strategy differences.
- Before enabling comparable mode, verify the BMP strategies share the
  relevant baseline, forcing, geography, outlet definitions, pollutant units,
  assessment period, and cost conventions. BMI metadata alone does not prove
  these conditions.
- Chart appearance may be cluttered for very large strategy sets. Chart lines
  sample thresholds for display only; report probabilities use exact scenario
  counts with no resampling.

### Validation, publication and reproducibility

All source ensembles must be complete and internally consistent with their
selected-backend seed schedule, index manifest and original scenario summaries.
Unknown, duplicated, or missing strategies and mismatched target identities
are rejected before output publication. Input files are **read-only** and
output destinations cannot equal an input/configuration file. Comparisons
store source-file SHA-256 digests so exact inputs are traceable. Repeated
execution with unchanged inputs produces byte-identical report and SVG files.

Reports and SVGs are each published by same-directory atomic replacement.
**They are not published as one multi-file transaction**: an I/O failure
while publishing a later SVG can leave earlier outputs updated, though
scientific source files remain unchanged. The ensemble JSONs are fully read
into memory; large ensembles may require substantial RAM.

## Uncertainty in strategy differences

### Required comparability and design declarations

strategy-uncertainty refuses a strategy-comparison comparison in `descriptive` mode. You must first
assert a scientifically comparable set of runs using the existing strategy-comparison
fields:

```json
{
  "schema_version": 1,
  "primary_target": "Outlet 1 TN",
  "comparison_mode": "comparable",
  "scientific_comparability_confirmed": true,
  "scientific_model_id": "reviewed-science-and-domain-v1",
  "strategies": [
    {"name": "Baseline", "ensemble_result": "results/baseline.json"},
    {"name": "Expanded buffers", "ensemble_result": "results/buffers.json"}
  ]
}
```

As in strategy-comparison, `comparable` mode requires the same backend type and exactly
the same full BMI index manifest (pollutants, outlets, parcels and other domain
indices). These checks are **necessary but insufficient**: the analyst must
also verify the same scientific equations, inputs/forcing distribution,
model-domain definitions, baseline and costs/uncertainty conventions. The
`scientific_model_id` remains an analyst assertion, not a verified fingerprint.

strategy-uncertainty additionally requires one of two explicitly confirmed sampling
designs (a separate `uncertainty.json` file):

**Independent ensembles:**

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

This resamples scenario realizations **independently within each strategy**.
The software rejects overlapping *worker seeds* across the supplied
ensembles, to guard against accidentally treating shared random streams as
independent data. Different seeds alone do **not** prove probabilistic
independence: the analyst must verify the actual stochastic design. Scenario
counts can differ. There must be at least two realizations per strategy.

**Paired / verified common-random-number ensembles:**

```json
{
  "schema_version": 1,
  "sampling_design": "paired",
  "sampling_design_confirmed": true,
  "pairing_id": "documented-aligned-input-draws-v1",
  "n_bootstrap": 2000,
  "confidence_level": 0.95,
  "random_seed": 91
}
```

This resamples **the same scenario indices for both strategies** within each
bootstrap replicate, retaining the correlation induced by their shared
underlying uncertainty draws. The software requires matching ordered scenario
IDs and worker seeds, equal scenario counts, and a nonempty `pairing_id`.
These are *metadata checks only*. Matching random seeds cannot establish
actual pairing, because strategy-specific random draws can branch differently
and may consume random numbers in a different order (for example, BMP costs or
AFO recovery). **Only use `paired` if you intentionally designed, verified,
and documented the alignment of the scientific uncertainty realizations.**

If two ensembles have overlapping worker seeds but no verified matched-draw
design, **neither independent nor paired inference is justified by metadata**.
Regenerate with verified independent streams, or redesign them to support
actual paired common-random-number sampling. No automatic pairing occurs.

### Run after strategy-comparison

Your target-attainment `decision_support.json` supplies the same named pollutant/outlet
mass targets and optional total implementation budget to each strategy.

Run:

```bash
python -m basin_bmp_sim.analysis.strategy_uncertainty \
    strategies.json \
    decision_support.json \
    uncertainty.json \
    outputs/strategy_uncertainty.json \
    --chart outputs/strategy_uncertainty_intervals.svg
```

The optional chart shows **B-minus-A differences in mean signed annual mass
removed**, with percentile intervals for the primary target. The dashed line
marks zero difference. It supports up to 60 strategy pairs to avoid unreadable
SVGs; omit `--chart` for larger sets. The original strategy-comparison SVGs and JSON are
not modified.

The uncertainty config accepts the required `schema_version`,
`sampling_design`, `sampling_design_confirmed`, optional `pairing_id` (paired
only), `n_bootstrap` (integer 200–50,000; default 2,000), `confidence_level`
(finite number from 0.5 to less than 1; default 0.95), and `random_seed`
(unsigned 64-bit integer; default 0). Unknown fields and ambiguous design
choices are rejected before publication.

### Output interpretation

For each pair, the `difference_b_minus_a` is computed directly from the
original scenario arrays. `bootstrap_percentile_interval` is the specified
central percentile interval of resampled differences. `bootstrap_fraction_favoring_b_with_half_ties`
is the fraction of bootstrap *mean differences* in the favorable direction,
awarding half credit for exact ties. **This is not a Bayesian posterior
probability or a calibrated probability that a management strategy is better.**

`single_realization_probability_b_greater_with_half_ties` for mass reduction,
and `single_realization_probability_b_cheaper_with_half_ties` for costs,
answer a separate question: the empirical chance of winning for one draw.
With independent ensembles this compares **all cross-product pairs** of draws
without assuming matched indices. With a paired design it compares only
**matched pairs**. Exact ties each count as one half. These are conditional
empirical probabilities, not model-validation measures.

The bootstrap uses a seeded NumPy random generator, percentile intervals,
and bounded-memory resampling batches. Different seeds generally lead to
slightly different interval endpoints; fixed inputs/configuration/seed produce
byte-for-byte repeatable output. Confidence limits are **not adjusted** for
multiple strategies, targets or comparisons. With small scenario counts, skew,
rare events or probabilities near 0/1, percentile intervals may be too narrow
or have poor coverage; this tool does not offer BCa, clustered/block bootstrap,
importance weighting or formal hypothesis tests. Do not interpret a single
unadjusted interval excluding zero as a definitive decision rule.

Uncertainty output includes each exact ensemble-source SHA-256 digest, the
scientific model assertion, target definitions, selected design and `pairing_id`,
resample count, seed, level, and calculation/assumption notes. No model
calibration or inferential conclusions are inferred from these fields.

### Validation and reproducibility

- Original ensemble files, scenario-definition files and checkpoints are
  **read-only**. The report and optional SVG are newly generated files.
- The report refuses to overwrite any input ensemble or configuration file,
  or to use the same destination for the report and SVG.
- JSON and SVG are each written through an atomic, same-directory replacement;
  **they are not a single multi-file transaction**.
- target-attainment's complete-ensemble and seed-schedule checks run before analysis;
  mismatched model backends or index manifests fail validation.
- Test using `python -m pytest tests/test_phase16_strategy_uncertainty.py -v`,
  followed by `python -m pytest tests` in the project's fully equipped Python
  environment. Existing numerical-golden and replay tests remain authoritative
  for model calculations.

## Realization-aligned sensitivity

### 1. Record actual features for each realization

Supply a JSON file matching schema version 1. The example values below are
**illustrative only**; replace both values and identity fields with the values
actually recorded during each BMI scenario. They must correspond exactly to
the `scenario_summaries` rows in the ensemble, in order.

```json
{
  "schema_version": 1,
  "sampling_design": "independent",
  "sampling_design_confirmed": true,
  "trace_provenance": "Versioned sampling script and run log, with source commit and variable definitions",
  "features": [
    {"name": "precipitation_multiplier", "units": "1", "role": "sampled_input"},
    {"name": "baseline_n_kg_ha_yr_multiplier", "units": "1", "role": "sampled_input"},
    {"name": "number_of_bmps_selected", "units": "count", "role": "realized_diagnostic"}
  ],
  "realizations": [
    {"scenario_id": 100, "worker_seed": 123, "values": [0.9, 1.1, 4]},
    {"scenario_id": 101, "worker_seed": 456, "values": [1.1, 0.8, 6]}
  ]
}
```

In actual use there must be one row for **every** ensemble scenario, matching
both `scenario_id` and `worker_seed`. The trace requires an explicit assertion
that realizations are independent; matching IDs/seeds alone cannot verify
independence. If your ensemble has dependent or weighted draws, the input-sensitivity
IID bootstrap is not appropriate. The application validates identity fields
against the selected-backend ensemble and also validates the ensemble's own seed
schedule and original scenario results. It checks finite, numeric values;
unique named features; and explicit units and roles. It rejects missing or
extra fields, non-finite values, booleans masquerading as measurements,
corrupted ensemble summaries and re-ordered trace rows. These checks cannot
independently verify that a logged input was truly used by the scientific
model: `trace_provenance` is an analyst statement.

Feature `role` may be `sampled_input` or `realized_diagnostic`. A diagnostic
could be selected BMP count, a realized application fraction, or another
quantity derived during execution. Such a diagnostic can be informative but
cannot be interpreted as a parameter intervention. **Do not use costs or
outlet reductions as sampled inputs to explain themselves.** When input data
are unavailable, the responsible result is to report that sensitivity cannot
yet be evaluated, rather than guessing reconstructed draws.

### 2. Specify pollutant targets

Use the existing target-attainment `decision_support.json` definition. Example:

```json
{
  "schema_version": 1,
  "targets": [
    {
      "name": "Outlet 1 nitrogen",
      "pollutant": "TN",
      "outlet_oid": "1",
      "minimum_removed_mass_kg": 100
    }
  ]
}
```

The labels and outlet identifiers must match the BMI index manifest in the
ensemble. The signed reduction threshold is inclusive (`removed_kg >= target`)
and **not** an absolute concentration standard. The target-attainment budget, if any,
is not used as a predictor; implementation cost is analyzed separately.

### 3. Configure bootstrap sampling

Create `sensitivity.json`:

```json
{
  "schema_version": 1,
  "n_bootstrap": 1000,
  "confidence_level": 0.95,
  "random_seed": 17,
  "primary_target": "Outlet 1 nitrogen"
}
```

- `n_bootstrap`: integer 200–5,000 (default 400).
- `confidence_level`: a finite number in [0.5, 1) (default 0.95).
- `random_seed`: unsigned 64-bit integer (default 0).
- `primary_target`: one of the named targets; defaults to the first target.

The bootstrap uses the same row indices for each feature/outcome within each
resample. Each feature/outcome pair uses its own deterministic slice of the
seeded generator. If fewer than 95% of resamples yield defined rank
correlations (e.g. due to rare binary attainment events), the interval is
`null`; the report gives counts of valid and undefined resamples. There must
be at least four realizations. With small ensembles, rare events or a large
number of candidate features, correlations and intervals are unstable; no
multiplicity adjustment is attempted.

### 4. Run the optional analysis

```bash
python -m basin_bmp_sim.analysis.input_sensitivity \
    outputs/ensemble.json \
    input_trace.json \
    decision_support.json \
    sensitivity.json \
    outputs/input_sensitivity.json \
    --chart outputs/input_sensitivity.svg
```

`--chart` is optional. It creates a deterministic, XML-escaped SVG showing
signed rank correlations with the **primary target's annual mass removal**.
The chart supports up to 40 features to remain legible; JSON supports 100.
Charts are labelled descriptive and deliberately omit claims of variance
attribution. The report also contains the cost, binary-attainment and
all-target associations.

The report embeds SHA-256 hashes for the complete input ensemble and trace,
the documented trace provenance, source roles/units, the seed and confidence
settings, complete association estimates and intervals, and methodological
limitations. The original files are read-only. The output JSON and optional
SVG are atomically replaced **independently** (not as a multi-file transaction),
and no output may collide with any input file.

## Automatic trace and ledger export

### Scope and scientific meaning

input-sensitivity accepted a *manually supplied* realization-aligned feature matrix. The opt-in exporter extracts the **actual realized values already
recorded** in the `CoupledReplayRecord` replay definitions embedded in selected-backend BMI ensembles. The exporter does **not** run a scientific model, generate
new random draws, change RNG state, or alter the ensemble/checkpoint/replay files.
Its output is deterministic for an unchanged ensemble.

**Scope deliberately limited to saved BMP realization data.** The replay
records contain placement identities and practice codes, sampled/fixed physical
designs and treatment fractions, signed pathway efficiencies, failures, AFO
recovery gains, and realized costs. They do **not** contain every separately
sampled baseline PLET hydrology, nutrient concentration, soil-erosion, AFO
excretion, or statistical load-distribution input. trace-export **does not pretend
these unsaved inputs can be recovered** from a worker seed or resampled
distributions. No formal variance attribution or Sobol index is produced.

Two optional artifacts are available:

1. **input-sensitivity-compatible summary trace** (exact trace schema version 1): one
   row per scenario aligned by scenario ID and worker seed, with explicit units
   and source provenance. All features have `role: realized_diagnostic`, even
   when sourced from actual sampled efficiencies, because **aggregated sums**
   are downstream of stochastic BMP selection/placement. They cannot be
   interpreted as independent input effects.
2. **Detailed realization ledger** (schema version 1): a self-contained copy
   of the actual recorded placement values, with the complete index manifest
   and the SHA-256 digest of the original ensemble. These values may reflect
   either fixed or stochastic inputs. This ledger avoids reconstructing draws
   from the distributions and supports independent inspection.

Every row reports:

- Total realized BMP count and failed BMP count (`count`).
- Sum of BMP physical-design `cost_quantity_ha` (`ha`), and sum of treated
  parcel fractions (`1`); fractions are summed across *placements* so an
  upstream parcel treated by multiple BMPs may contribute multiple times.
- Sum of recorded AFO recovery gain fractions (`1`), across all placements.
- Realized placement count for each CPS code (`count`).
- Signed sum of recorded BMP efficiency values for each ordered pollutant and
  pathway (`1`). These are efficiencies as **drawn/recorded**, not achieved
  whole-watershed effectiveness or pollutant mass reduction. Negative values
  are retained. A zero for an unselected practice means **no realized draw**,
  not a scientific zero-effect draw.

The exporter intentionally does **not** use observed costs or outlet mass
reductions as predictor features for those same outcomes. The detailed ledger
still retains realized BMP costs because those are part of the original replay
and needed for audit/replay, not to claim independent cost predictors.

The input-sensitivity analysis accepts up to 100 features. An unusually large
CPS×pollutant×pathway domain exceeding 100 trace columns is rejected with an
explanation; the original ensemble remains unaffected.

### Export after an existing BMI ensemble

Use a completed selected-backend model-neutral ensemble JSON:

```bash
python -m basin_bmp_sim.analysis.realization_trace \
    outputs/ensemble.json \
    outputs/bmp_realization_trace.json \
    --ledger outputs/bmp_realization_ledger.json
```

Or write the files automatically when the selected BMI ensemble finishes:

```bash
basin-bmp-sim \
    --backend-selection ensemble_selection.json \
    --coupled-result outputs/ensemble.json \
    --input-trace-result outputs/bmp_realization_trace.json \
    --input-ledger-result outputs/bmp_realization_ledger.json
```

`--input-ledger-result` is optional, but it requires `--input-trace-result`.
These flags are **only** accepted for selected BMI ensembles; they are not
part of the native annual YAML/Parquet CLI. Existing backend-selection
schema versions 1, 2 and 3 remain valid, without new required keys.

The selected-backend BMI generator uses the documented independent worker seed
schedule, which is the basis for setting `sampling_design_confirmed: true`
for the native backend. For an **external** scientific backend, the exporter
cannot confirm independence of any additional model-specific draws. It
requires the analyst to explicitly attest to an IID ensemble design by adding
`--confirm-external-independent-draws`. This assertion is recorded in the
trace provenance. It is not a statistical independence test.

### Use the trace with input-sensitivity

```bash
python -m basin_bmp_sim.analysis.input_sensitivity \
    outputs/ensemble.json \
    outputs/bmp_realization_trace.json \
    decision_support.json \
    sensitivity.json \
    outputs/bmp_input_associations.json \
    --chart outputs/bmp_input_associations.svg
```

The resulting Spearman correlations quantify **descriptive association of
realized BMP choices/efficiencies with costs or signed mass reduction**. Because
features reflect both selection and effect draws, they are not independent
model drivers. Formally attributing baseline or parameter uncertainty requires
instrumenting scientific samplers with **named, scoped input draw events**,
including parcel, pollutant, model parameter, sample group and distribution.
That is a separate next step, not accomplished by replay extraction alone.
