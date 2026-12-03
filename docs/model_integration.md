# Integrating a model formulation

[Documentation index](index.md) | [Evaluation configuration and results](inventory_evaluation.md) | [Terminology](terminology.md)

The framework evaluates physical BMP inventories through a small Python
callable contract. The selected evaluator can use Python calculations, an
external executable and files, or another model-specific execution mechanism.
The primary study workflow does not require BMI, a model clock, grids, mutable
variable accessors, or an incremental operation for each BMP.

Run configured studies and report their completed results with:

```bash
basin-bmp-run path/to/study.yaml outputs/study
basin-bmp-report outputs/study
```

The [advanced commands](advanced_commands.md) expose individual stages.
One study uses one evaluation definition; use separate evaluations of retained
inventories or separate studies to compare model formulations.

## Public contract

An importable factory receives resolved scientific input files and a parameter
mapping:

```python
factory(parameters, input_files) -> evaluator
evaluator(inventory, rng) -> metric_values
```

The factory returns a function or callable object. No framework base class is
required. The public requirements are:

| Member or behavior | Requirement |
|---|---|
| Callable `evaluator(inventory, rng)` | Return the selected scalar metrics for one complete inventory. |
| `metric_specs` | Required nonempty list/tuple declaring exactly the selected outputs, using metric dictionaries with the `evaluation.yaml` fields or `contracts.evaluation.MetricSpec` objects. |
| Scientific compatibility checks | Validate parameters, assets, spatial coverage, practice interpretation and design dimensions before expensive model execution where possible. |
| Independent mutable scientific state | Create or reset state for every evaluation. Immutable input data may be cached. |
| `rng_policy` | Optional nonempty string identifying the evaluator's documented sampling policy. It must agree across parameter sets in a run. |
| `evaluate_with_impacts(inventory, rng)` | Optional method returning aggregate metrics and the existing ordered BMP-impact records. Required when the evaluation requests attribution. |
| `close()` | Optional callable used to release resources owned by a prepared evaluator. Resource-owning integrations should provide it; plain functions need no artificial method. |

The framework checks metric names, units, spatial and temporal support,
locations, paired-baseline flags, finite results and impact reconciliation.
These checks do not establish the scientific suitability of a process
representation or a spatial mapping. The evaluator author owns that reasoning
and its verification against appropriate scientific evidence.

### Minimal example

This example counts physical implementations. It is a contract demonstration,
not an environmental prediction:

```python
def create_evaluator(parameters, input_files):
    if parameters or input_files:
        raise ValueError("This evaluator takes no parameters or input files")

    def evaluate(inventory, rng):
        return {
            "project_count": {
                "basin": {"scenario": len(inventory["placements"])}
            }
        }

    evaluate.metric_specs = [
        {
            "name": "project_count",
            "unit": "projects",
            "spatial_support": "study_area",
            "location_ids": ["basin"],
            "temporal_support": "implementation snapshot",
        }
    ]
    return evaluate
```

Use the import path of this factory in `evaluation.yaml` and declare the same
metric there. See the [evaluation schema](inventory_evaluation.md#evaluation-configuration-and-result-contract)
for the other required configuration fields. Unknown or missing metric names
and locations are errors; the runner does not perform implicit unit conversions.

The existing `reference_backend.inventory_demo` is a larger independent
example with paired non-pollutant metrics and optional attribution. It does not
import framework scientific code.

## Ownership of setup and cleanup

The framework's `execution.evaluation.open_evaluator` helper prepares and
validates an evaluator, then closes its resources when its owned lifetime ends.
Both disk and streaming workflows use this execution boundary.

The disk runner prepares once per parameter set and closes that evaluator after
its inventories and repetitions. Streaming prepares once per parameter set per
worker session and reuses those evaluators across bounded batches. Normally
exiting sessions close their evaluators before the parent publishes completion.

If the factory returns an object and its metric declaration or another
preparation check fails, the framework still calls its valid `close()` method.
If the factory raises before returning an evaluator, the factory must clean up
any resources it partially allocated. Close methods should tolerate cleanup
after a failed evaluation.

If evaluation and cleanup both fail, the framework preserves the evaluation
error and reports the cleanup error separately. A cleanup error after otherwise
successful execution fails the run. The lower-level `evaluate_inventory`
function does not close a caller-owned evaluator; use `open_evaluator` around
the lifetime of a resource-owning evaluator.

An evaluator may cache immutable scientific inputs between calls. It must
start each call with the correct independent mutable state; the framework
cannot reset a third-party model's private state for it. A fresh copy of the
physical inventory is passed to each evaluation.

Resource-owning objects can use a pattern such as:

```python
class FileEvaluator:
    metric_specs = [...]  # Exact metrics returned by this integration.

    def __call__(self, inventory, rng):
        # Create a private working directory for this evaluation.
        # Translate the inventory and supplied scientific inputs.
        # Execute the program, check its status, and read its outputs.
        # Return only the declared metric/location/baseline/scenario mapping.
        ...

    def close(self):
        # Release owned processes, datasets, sessions and temporary resources.
        ...
```

For an executable, pass arguments as an argument list, use isolated working
directories, and treat a failed process or malformed output as an evaluation
failure. The integration can implement a process timeout where needed.
The ordinary callable interface does not promise that an arbitrary in-process
model can be interrupted safely midway through its calculation.

The framework publishes completion only after successful work and integrity
checks. Streaming resume operates at committed batch boundaries: an
uncommitted batch may be recomputed even when some of its evaluations finished
before the failure. A resource-owning evaluator should clean up on normal
success and exception paths; abrupt process or machine termination can still
require external resource recovery.

## Scientific interpretation and paired results

The physical inventory describes what is implemented. The evaluator interprets
those practices, designs and affected locations for its scientific formulation.
It must reject unsupported input meanings rather than ignore a BMP or invent
a zero effect. Costs and physical design values remain inventory-owned.

For a paired metric, return both `baseline` and `scenario`:

```python
{
    "recharge_volume": {
        "basin": {"baseline": 100.0, "scenario": 125.0}
    }
}
```

The framework adds `change = scenario - baseline`. It does not decide whether
a positive or negative change is beneficial. Document the assessment period,
units, spatial aggregation and the meaning of the baseline.

Use matched forcing, scientific parameter realization and appropriate initial
conditions for baseline and treatment comparisons. Equal random seeds alone
do not establish matched environmental draws when code branches consume random
numbers differently. A deterministic evaluator may ignore the supplied RNG.
An external program may use a seed derived from it, with the translation
documented as part of the integration's sampling policy.

The current result contract contains scalar metrics at declared locations.
The underlying model may resolve time series, rasters or complex internal
fields; its evaluator extracts the requested summaries. Full scientific fields
are not automatically part of the generic output schema.

## Optional individual BMP impacts

Attribution is optional. An evaluator can use scientifically valid incremental
calculations or execute a whole model for a baseline and each cumulative BMP
prefix. For `N` BMPs, the latter can require `N + 1` complete simulations per
scientific realization.

State the order and the attribution method. An arbitrary fixed order may be an
explicit analytical assumption; interacting BMPs can have different ordered
marginal contributions under another ordering. Attribution order is not a
physical installation schedule.

Return one signed contribution for each placement in the inventory's order.
For each paired metric/location, contributions must reconcile with the total
change within the existing numerical tolerance. Aggregate results alone do not
justify fabricating individual effects. See [graphical reporting](graphical_reporting.md).

## Inputs, provenance and the bundled annual evaluator

Declare external scientific files, directories, executable assets and relevant
additional source files in `input_files`. The runner fingerprints declared
assets and the discoverable factory source. It does not discover arbitrary
third-party dependencies or inspect an external program to infer its inputs.
Keep inputs and software stable for the whole run.

The canonical bundled factory is:

```yaml
factory: basin_bmp_sim.science.annual.evaluator:create_evaluator
input_files:
  model_config: formulation.yaml
```

The file runners discover the bundled formulation's nested scientific assets.
The former `basin_bmp_sim.interfaces.annual_inventory_evaluator:create_evaluator`
path temporarily forwards to the same implementation and receives the same
asset discovery. Existing YAMLs can migrate to the canonical path without
changing scientific inputs or calculations.

Direct Python code should use `contracts.evaluation` for metric declarations
and `execution.evaluation` for evaluator loading, lifetime and invocation.
The former `interfaces.inventory_evaluation` imports remain forwarding
compatibility imports during this transition.

## Migration scope

Existing custom evaluators must now declare `metric_specs`. Copying the
requested labels onto an evaluator without checking their meaning does not
satisfy the scientific contract. Existing function signatures, scalar result
schema, paired-change sign and evaluation seed policy are unchanged.

The model-neutral evaluation boundary is established. Figure renderers now
live under `analysis.reporting`, persisted annual trajectories under `outputs`,
and software checks under `verification`. See the
[source ownership and import guide](terminology.md#source-ownership).
The older
annual BMI execution path is still present while its direct-call replacement
and API retirement are developed. New integrations should use the evaluator
contract documented here. Removal of BMI, the broader generation/scientific
source reorganization, and replacement of BMI-specific release checks remain
subsequent work. The version-4 verification reports retain the existing annual
BMI scope; their schema and terminology migration does not establish evidence
for the planned execution replacement.
