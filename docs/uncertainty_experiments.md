# Uncertainty representation and controlled experiments

[Documentation index](index.md) | [Independent evaluation](inventory_evaluation.md) | [Standalone generation](standalone_generation.md)

For a runnable example, see the [independent workflow tutorial](../examples/independent/readme.md).

For water-quality planning, the framework separates uncertainty in BMP implementation and costs from uncertainty in pollutant generation, transport and BMP performance. The same separation applies to other environmental management problems. Generate inventories once and evaluate them under alternative scientific
assumptions. A probability distribution is a representation of uncertainty, not
an identification of its source or nature.

## What is uncertain, and why?

Classify uncertainty relative to the study question, information and spatial and
temporal scales. Aleatory uncertainty describes variability conditional on a
specified model and its parameters. Epistemic uncertainty reflects incomplete
knowledge and may be reduced with better evidence. Structural uncertainty is
usually epistemic: the choice of equations, processes, spatial discretization or
model representation is uncertain. Mixed describes sources that cannot usefully
be separated with available information. Future human decisions may exhibit
both variability and incomplete knowledge; a chosen management strategy is a
controlled decision, not necessarily a random variable.

| Source | Aleatory interpretation | Epistemic interpretation |
|---|---|---|
| Implementation | Differences in adoption and placement among plausible futures | Unknown adoption probabilities and eligibility |
| Design | Variability in actual installed dimensions | Incomplete knowledge of design distributions |
| Economic | Variable future labor and material costs | Uncertain cost estimates or price distributions |
| Environmental | Weather and environmental fluctuations | Unknown parameters, initial conditions or pollutant generation |
| Performance | Variable performance or failure events conditional on conditions | Unknown mean performance or failure probability |

A wetland efficiency function versus a residence-time-based process model is
an example of structural uncertainty. A cover crop's field-to-field efficiency
variability conditional on its true distribution differs from uncertainty in
that distribution's mean. Neither is Monte Carlo sampling error, which arises
from estimating quantities using finitely many simulation draws.

For methodological context see the National Research Council, *Environmental
Decisions in the Face of Uncertainty* (2013), https://doi.org/10.17226/12568,
and U.S. EPA, *Guidance on the Development, Evaluation, and Application of
Environmental Models* (2009), EPA/100/K-09/003. The classifications here are
scientific interpretations, not automatic properties of parameter names.

For example, use fixed physical inventories with a deterministic water-quality evaluator to investigate implementation variability, then repeat the same inventories while varying BMP failure and load generation assumptions. The [bundled annual evaluation adapter](bundled_models/independent_inventory.md) permits epistemic sampling of the failure probability and failure multiplier; repeated scientific evaluations can sample conditional failures. Other parameter uncertainties can be supplied in scientific input tables or custom evaluators. A fixed probability of failure does not imply that the occurrence of failure is epistemic, nor that every repeated response is aleatory.

## Run a balanced crossed/nested experiment

Use the same evaluation configuration and command as the [independent evaluation
quick start](inventory_evaluation.md). Add the following top-level block to that
configuration and remove `increment_mm` from its fixed `parameters` mapping.
This is an illustrative recharge calculation, not a validated model.

```yaml
experiment:
  parameter_sets: 20
  replicates: 10
  # Optional subset; omit to use every inventory.
  inventory_ids: [1, 2, 3]
  parameter_draws:
    increment_mm:
      classification: epistemic
      distribution: uniform
      low: 5
      high: 15
  sources:
    - name: response_variation
      classification: aleatory
      scope: realization
      description: Illustrative variability around the sampled mean recharge increment
    - name: bmp_placement
      classification: mixed
      scope: realization
      description: Conditional on the original inventory generation strategy

targets:
  - name: recharge_goal
    metric: recharge_volume
    location: basin
    quantity: change
    operator: '>='
    threshold: 100
```

With three physical inventories, 20 outer parameter sets and ten repetitions,
this design produces 600 scientific evaluations. All selected inventories are
crossed with every outer parameter set, and repetitions are nested within each
parameter-set/inventory combination. The outer draws are shared, not resampled
for each inventory. The model factory is initialized once per parameter set
with the fixed parameters plus its sampled parameters. It must reset mutable
scientific state between calls. The run records every sampled parameter value.

`parameter_sets` and `replicates` are positive integers. Select a nonempty,
unique subset of inventory IDs or omit `inventory_ids`. The complete original
inventory ensemble is still integrity-checked. Multiple parameter sets require
one or more `parameter_draws`. Each draw must explicitly be epistemic and must
not also appear as a fixed parameter. Currently supported numeric distributions:

| Distribution | Fields | Constraints |
|---|---|---|
| `uniform` | `low`, `high` | finite increasing bounds |
| `normal` | `mean`, `sd` | finite mean, positive finite SD; unbounded |
| `discrete` | `values` | at least two distinct finite numbers, equal probability |

These are independent named marginal draws; the framework does not infer
physical bounds, correlations or posterior distributions. Use a scientifically
appropriate distribution; for correlated or constrained parameters, implement
a joint sampler in the scientific workflow rather than treating these marginals
as a joint distribution. No automatic rejection/resampling of invalid physical
parameter values is performed; the evaluator may reject invalid parameter sets.

`experiment.sources` is optional descriptive metadata. Each entry has a unique
`name`, `classification` (`aleatory`, `epistemic`, `structural`, `mixed`),
`scope` (`ensemble`, `parameter_set`, `realization`, `region`, `parcel`, `bmp`)
and `description`. These declarations are recorded, not executable sampling
instructions. A model remains responsible for how these sources affect science.

## Sampling scopes and random streams

The outer draw stream is keyed by the evaluation base seed, parameter-set ID
and parameter name. The inner evaluation stream is keyed by base seed,
parameter-set ID, inventory ID and repetition ID. Neither depends on iteration
order or generator/cost streams. Existing configurations without `experiment`
retain their original single-evaluation seed policy and output filenames.

Models can implement more fine-grained sampling using the public helper
`basin_bmp_sim.interfaces.uncertainty.scoped_rng`. For instance, in the evaluator:

```python
from basin_bmp_sim.interfaces.uncertainty import scoped_rng

# Draw one root at a documented, stable point in this evaluation.
root = int(rng.bit_generator.random_raw())
regional_rng = scoped_rng(root, "region", "region-A", "rainfall")
parcel_rng = scoped_rng(root, "parcel", "field-A", "soil_parameter")
bmp_rng = scoped_rng(root, "bmp", "field-A", 1, "failure")
```

Use stable IDs, meaningful parameter/process names, and parent identifiers as
needed. A repeated key recreates the same stream, so retain the generator if
multiple draws from the stream are needed. A realization-specific root gives
region/parcel/BMP draws that are shared only within that evaluation. For a draw
that must be shared across an outer parameter set or the whole ensemble, use
an appropriate shared root (or the factory's outer parameter values); the helper
cannot infer the required root from a scope name. These are RNG mechanisms,
not evidence that physical quantities are independent. The evaluator must
implement correlations, joint draws, state resets, and matched baseline/scenario
forcing where needed. In particular, passing identical seeds to two models does
not ensure identical forcing if the models use their streams differently.

## Experiments supported

| Scientific question | Design |
|---|---|
| Implementation variation | Many inventories; deterministic evaluator; fixed parameters |
| Scientific variability conditional on a fixed inventory | Select one inventory; one parameter set; multiple repetitions |
| Epistemic parameter uncertainty | Fixed inventory; multiple outer parameter sets; deterministic evaluator or repeated inner sampling |
| Joint implementation and scientific uncertainty | Multiple inventories, outer parameter sets and repetitions |
| Structural uncertainty | Evaluate identical inventories with alternative model factories; match metric definitions and supports |
| Strategy contrasts | Generate separately under each strategy; use controlled evaluation conditions and compare distributions |

Costs can be changed at generation. If a budget is binding, this may change
physical inventories. This is a legitimate joint implementation/economic effect,
not pure cost uncertainty. The crossed experiment does not regenerate inventories
at each epistemic draw; uncertainty in adoption probabilities or physical design
hyperparameters is not separated automatically. Generate additional ensembles
under those assumptions for such a study. Likewise, multiple structural models
are separate runs, not randomly selected by this runner.

## Interpret the outputs

The run manifest records experiment design, selected IDs, sampled parameter
values, targets and seed policy. Scientific result files are named
`evaluation_<inventory_id>_<parameter_set_id>_<replicate_id>.json`; each contains
all three IDs, seed and inventory hash. The manifest counts unique inventories
and scientific evaluations separately. The summary counts BMPs and costs once
per physical inventory, not once per scientific repetition.

Each metric/location/quantity has pooled descriptive statistics and conditional
statistics by parameter set and by inventory. It also reports an exact variance
partition of the finite balanced grid. Let `Y[o,i,r]` denote a scalar response,
`M[o,i]` the mean over repetitions, `A[o]` and `B[i]` the marginal means over
inventories and parameter sets respectively, and `G` the grand mean. With equal
weights and population (not sample) variance, the four terms are:

- Between parameter sets: mean of `(A[o] - G)^2`.
- Between inventories: mean of `(B[i] - G)^2`.
- Interaction: mean of `(M[o,i] - A[o] - B[i] + G)^2`.
- Within combination: mean of `(Y[o,i,r] - M[o,i])^2`.

Their sum is the empirical population variance of all responses, up to floating
point error. Fractions are null if total variance is zero. The terms are in
squared response units. A singleton axis yields zero observed variation for that
axis, not evidence that the corresponding real-world uncertainty is absent.

**This is a descriptive finite-grid decomposition, not an unbiased estimator of
population variance components, a causal attribution or a Sobol analysis.**
Finite inner-repetition noise affects the estimated cell and marginal means.
Within-combination variation is aleatory only if the evaluator restricts those
draws to aleatory sources; outer and inventory effects are conditional on the
experiment's scientific design. Interactions are retained rather than assigned
to either source. Pooled sample SD and empirical quantiles are descriptive;
repeated evaluations sharing parameters or inventories are not independent
observations. No independent-draw confidence interval is calculated.

Optional targets also work in the ordinary evaluation workflow. Each named
target specifies one declared `metric`, `location`, `quantity` (`scenario`, or
`baseline`/`change` for paired metrics), inclusive `operator` (`<=` or `>=`)
and finite `threshold` in that metric's units. The summary records counts and
empirical fractions, including fractions by parameter set for experiments.
These fractions are conditional on the chosen inventory sample, parameter
assumptions and model; they are not unconditional probabilities of success.
No automatic favorable direction is assumed.

For a matched comparison of alternative models on the same inventories, the
Python function `basin_bmp_sim.analysis.uncertainty_experiment.compare_matched_evaluations`
accepts two lists of verified result records and the metric declarations from
each run (parsed with `parse_metrics`). It checks matching metric definitions,
experiment IDs, inventory hashes and evaluation seeds, and summarizes
right-minus-left contrasts. The caller must verify both manifests and result
hashes and ensure meaningful scientific pairing. Strategy contrasts with
different physical inventories are not matched by this function; compare their
distributions separately. A general strategy-comparison CLI, dependence-aware
confidence intervals, formal population variance estimation and nested physical
inventory generation are not implemented here.
