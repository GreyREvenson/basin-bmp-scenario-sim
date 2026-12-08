# Independent scientific evaluation of BMP inventories

[Documentation index](index.md) | [Standalone generation](standalone_generation.md)

For the original water-quality application, see [evaluation with the bundled annual pollutant models](bundled_models/independent_inventory.md). For a runnable demonstration of generalizability beyond water quality, see the [independent workflow tutorial](../examples/independent/readme.md).

Generate physical BMP realizations once, then evaluate them with one or more
independent scientific models. The evaluation interface is not a pollutant-load
or annual watershed-model contract. Its input is a complete ordered physical BMP
inventory; its output is a collection of explicitly declared numerical metrics.
An evaluator may represent pollutant loads (e.g., annual TN, TP or TSS export),
recharge, flood extent, habitat, carbon, or another response that can be expressed as a scalar for a specified
spatial and temporal support. The framework does not compute those responses,
convert their units, infer favorable directions, or aggregate spatial values.
The model determines how overlapping treatments, practice designs, and BMP
performance affect its response.

## Quick start

First use the [standalone generator](standalone_generation.md) to generate a
complete inventory ensemble. Save the following configuration as
`evaluation.yaml`, using the two parcel IDs and areas from the standalone
strategy in that guide. This example uses a **toy** evaluator, not a validated
recharge model. All parameter values are illustrative.

```yaml
schema_version: 1
evaluation_base_seed: 901
factory: reference_backend.inventory_demo:create_evaluator
parameters:
  parcel_area_ha: {field-A: 8.2, field-B: 4.1}
  baseline_recharge_mm: 100
  increment_mm: 10
  increment_sd_mm: 2
metrics:
  - name: recharge_volume
    unit: m3
    spatial_support: study_area
    location_ids: [basin]
    temporal_support: illustrative year
    paired_baseline: true
  - name: treated_area_proxy
    unit: ha
    spatial_support: parcel
    location_ids: [field-A, field-B]
    temporal_support: implementation snapshot
```

Use the evaluation YAML in a [study configuration](study_execution.md) and execute `basin-bmp-run` followed by `basin-bmp-report`. To evaluate previously saved inventories without regeneration, see [advanced commands](advanced_commands.md#reuse-identical-inventories).

The demonstration estimates baseline recharge volume as total study area times
baseline recharge depth (1 mm over 1 ha = 10 m³), and adds an illustrative
increment times a proxy for treated area. For each parcel it takes the maximum
of its treatment fractions, not a sum or geometric union. This is deliberately
not a hydrologic model or a defensible estimate of overlapping BMP treatment
footprints. Setting `increment_sd_mm` to zero makes the demonstration deterministic;
positive values sample a nonnegative (clamped normal) increment once per realization.

## Evaluation configuration and result contract

Required configuration fields are `schema_version` (1), `evaluation_base_seed`
(uint64), `factory` (an importable `module:callable`), and a nonempty list of
`metrics`. Optional `parameters` is a mapping passed unchanged to the factory;
optional `input_files` maps descriptive labels to files or directories. Optional
`experiment` and `targets` are documented in the [uncertainty guide](uncertainty_experiments.md). Paths
are resolved relative to the evaluation YAML (absolute paths also work). The
factory receives resolved `Path` objects. Declare all external model formulation data, configuration,
and additional source files needed for provenance. The bundled annual evaluator automatically discovers scientific inputs from its formulation YAML; see [its configuration guide](bundled_models/independent_inventory.md). Only use trusted
factories: this loads and executes Python code in the current process, not a
sandbox. The module must be installed or importable in the environment.

A metric declaration has the following fields:

| Field | Meaning |
|---|---|
| `name` | Unique response identifier (not restricted to predefined names). |
| `unit` | Explicit unit string, including `1` as a quoted string for dimensionless quantities. |
| `spatial_support` | Descriptive spatial support, e.g. `study_area`, `parcel`, `outlet`, `habitat_patch`. |
| `location_ids` | Nonempty list of distinct string identifiers, identical across all realizations. |
| `temporal_support` | Explicit description of the time support, e.g. `annual total`, `event peak`, `30-year mean`. |
| `paired_baseline` | Optional boolean (default false); require a matched baseline as well as scenario value. |

A factory must attach `metric_specs` declarations to the returned callable, using the same fields as the requested metrics. This is a nonempty list/tuple of metric dictionaries or `contracts.evaluation.MetricSpec` objects. The runner checks the declared metric names, exact units, spatial and temporal supports, locations and paired baseline flag before evaluating inventories; it does not perform implicit conversions. Location and metric order need not match. The bundled annual and demonstration evaluators already declare this contract. Custom callables without `metric_specs` must add truthful declarations before using the new contract. Generic YAML keys (including parcel IDs and arbitrary parameter names) are case-sensitive; exact duplicate keys are rejected.

There is no required annual timestep. Each location of each metric returns one
finite real number, potentially negative. All declared metrics and locations
must appear exactly once and no undeclared values are allowed. Use distinct
metric names or locations for different scalar time summaries; variable-length
time series, rasters, and full spatial fields are not part of this contract.
Underlying models may calculate or archive these separately. A location's
geometry and the semantics of time/units are the evaluator and analyst's
responsibility; the interface validates identifiers and numeric values, not
scientific dimensional consistency.

## Implement an independent evaluator

The factory is called once in the ordinary decoupled disk workflow (once per outer
parameter set in an [uncertainty experiment](uncertainty_experiments.md)), then
the returned callable is invoked for inventories in realization-ID order. An evaluator must reset mutable scientific
state between calls and avoid order-dependent side effects. It receives a fresh
copy of the physical inventory and a NumPy `Generator`. A deterministic model
can ignore the RNG; a stochastic model or a deterministic model with sampled
parameters can use it. The model may also call an external executable itself.
The framework does not automatically adapt third-party models.

The runner owns the prepared evaluator's lifetime through the shared
`execution.evaluation.open_evaluator` context helper. If an evaluator provides
`close()`, the runner calls it after success or failure, including a validation
failure after the factory returns. A factory that fails before returning must
release its own partial allocations. Streaming prepares once per parameter set
per worker session and closes normally exiting sessions before publishing
completion. See the [model integration guide](model_integration.md) for
resource ownership, external programs, scientific compatibility and migration.

For example, the following is an intentionally trivial independent evaluator
whose declared metric is `project_count` with support `study_area`, location
`basin`, unit `projects`, and temporal support `implementation snapshot`.

```python
def create_evaluator(parameters, input_files):
    def evaluate(inventory, rng):
        return {"project_count": {"basin": {"scenario": len(inventory["placements"])}}}
    evaluate.metric_specs = [
        {"name": "project_count", "unit": "projects", "spatial_support": "study_area",
         "location_ids": ["basin"], "temporal_support": "implementation snapshot"}
    ]
    return evaluate
```

For a paired metric, return both `baseline` and `scenario` at each location.
The framework computes `change = scenario - baseline`, without assuming that an
increase or a decrease is favorable. For attribution to BMPs, the evaluator
should apply the same environmental forcing and uncertain parameters in the
baseline and scenario unless the scientific experiment explicitly defines a
different comparison. Merely supplying two numbers does not guarantee pairing.
No percent change is inferred (the baseline might be zero or negative).

A Python caller can use the same contract without file-based orchestration:

```python
from basin_bmp_sim.contracts.evaluation import parse_metrics
from basin_bmp_sim.execution.evaluation import evaluate_inventory, open_evaluator

# inventory: a physical inventory dict from BMPStrategy.generate or JSON
# create_evaluator: factory with the signature described above
# declarations: list of metric dictionaries
metrics = parse_metrics(declarations)
with open_evaluator(create_evaluator, parameters, input_files, metrics) as evaluator:
    result = evaluate_inventory(inventory, evaluator, metrics, evaluation_base_seed=901)
```

The API validates the physical inventory schema, placement IDs, treatment
fractions, cost consistency, and JSON data before evaluation. It does not infer
missing geometry, validate a model's spatial domain, or enforce a scientific
model's engineering/eligibility assumptions. The evaluator must verify these.
For the bundled formulations, set `factory: basin_bmp_sim.science.annual.evaluator:create_evaluator`.
See [model integration](model_integration.md) for custom factories and [source migration](source_migration.md) for earlier names.

## Evaluate a planner-defined inventory

For a plan selected with producers or returned by an external optimizer, translate the selected placements into one version-1 `bmp_inventory` dictionary. Map each placement to its host parcel and, where applicable, its feature ID. Record the practice code, physical design, treated parcels and fractions, placement order, and cost where known. The [physical inventory validator](../src/basin_bmp_sim/domain/inventory.py) defines the required fields and consistency checks. The [bundled water-quality evaluator](bundled_models/independent_inventory.md) also checks compatibility with its watershed inputs.

Pass this dictionary to the Python example above. Prepare an evaluator for each formulation and parameter set, then run its response replicates with distinct, reproducible evaluation seeds while keeping the dictionary fixed. Use this Python route for a plan translated from GIS or optimization results. The file-based evaluation command expects a completed inventory ensemble directory with its manifest and file hashes. See [reusing inventories](advanced_commands.md#reuse-identical-inventories).

## Uncertainty and reproducibility

The evaluation RNG is derived deterministically from the evaluation base seed
and inventory realization ID, in a domain separate from the generator's physical
and cost streams. It is independent of the inventory seed and evaluation order.
Use the same physical inventories with different evaluation seeds to investigate
scientific uncertainty while holding implementation fixed. Use the same
inventories with a deterministic evaluator to isolate implementation (and cost)
variation. Reuse identical inventory IDs, contents, and evaluation seeds across
models to support paired structural comparisons; equal seed values do not
imply equal environmental draws if models consume random numbers differently.

A sampled parameter can represent epistemic uncertainty (e.g. limited knowledge
of mean recharge response) or aleatory variation (e.g. environmental conditions),
or a mixture. The metric's units do not determine this classification. Choice
of model equations is structural, typically epistemic, uncertainty. Document the
meaning, scope and dependence of each draw in the scientific model. Independent
RNG streams help control experiments but do not establish physical independence
or separate the variance contributions. The ordinary run evaluates each inventory once. An optional
[controlled uncertainty experiment](uncertainty_experiments.md) crosses selected
inventories with sampled epistemic parameter sets and nested scientific
repetitions. It supports descriptive finite-grid variance partitioning, not
formal population uncertainty attribution.

## Output and integrity

Output directories must be new or empty and not overlap known inputs. The CLI
writes:

- `evaluation.yaml`: exact configuration bytes; paths in it remain relative to
  the original source, so retain that source and its assets.
- `run_manifest.json`: status, input inventory-manifest digest, configuration
  hash, metric schema, model factory, declared asset hashes, software manifest,
  evaluation seed policy and result hashes when complete.
- `evaluation_<id>.json`: inventory ID and content hash, inventory seed,
  evaluation seed, BMP count, total cost (unknown is null), and response values
  keyed by metric name and location. Paired metrics include baseline and change.
- `summary.json`: count, mean, sample SD (null for one realization), and 5th,
  50th and 95th empirical percentiles, independently for each metric/location/
  quantity; also BMP counts and known/unknown cost counts. Cost statistics are
  conditional on known costs, not estimates treating missing costs as zero.

The ordinary summary is descriptive, not a prediction interval or a formal
uncertainty decomposition. Experiment-specific filenames and summaries are
explained in the [uncertainty guide](uncertainty_experiments.md). The existing pollutant-specific target, strategy-comparison,
sensitivity and bootstrap utilities use the historical annual result-v2 schema; they do not
consume these outputs yet. The decoupled disk evaluator runs serially and retains
scalar evaluation results for exact percentile calculation. That runner does not
support resume or overwrite. The separate [streaming workflow](streaming_execution.md)
supports worker processes, checkpoint resume and configurable retention.

The generator records SHA-256 hashes of all exported inventories. The evaluator
requires a complete manifest with these hashes, checks the strategy and inventories
before and after evaluation, and fingerprints declared assets and discoverable
factory source. Failed execution leaves an incomplete manifest. Fingerprints detect
persistent changes, not edits made and reversed between checks. Undeclared external
dependencies are not comprehensively fingerprinted. Keep inputs and code immutable;
use only complete runs for ensemble analysis. See [run integrity](run_integrity.md).

## Graphical reporting

See [graphical reporting and optional BMP-level attribution](graphical_reporting.md) for the reporting CLI, cumulative implementation-response trajectories, and their assumptions. Attributed prefix changes are not necessarily independently simulated partial-inventory responses.
