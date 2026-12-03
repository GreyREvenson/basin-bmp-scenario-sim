# Annual BMI coupling and backend operation

[Documentation index](../index.md) | [Framework architecture](framework_architecture.md)

## Choose an execution path

| Selection | Input | Output | Scheduling |
|---|---|---|---|
| Native CLI | positional model YAML | Native Parquet, replay JSON, diagnostics | YAML `n_scenarios` and `parallel` |
| Selected backend v1 | startup and selection JSON | Single result JSON (schema 1) | One realization |
| Selected backend v2 | startup and selection JSON | Ensemble JSON (schema 2) | Serial, in memory |
| Selected backend v3 | startup and selection JSON | Ensemble JSON (schema 2) | Serial or spawned workers, checkpointed |

The native CLI uses the native annual watershed model and generator, coupled
through BMI; the selected-backend path can choose either the native model or
an independent annual backend. The existing generator reads native YAML in
both cases. A backend selection is not a YAML formulation switch. Selected
JSON outputs are not interchangeable with native diagnostic Parquet tables.

## Startup and selection manifests

Create `startup.json` (schema 1), with paths relative to that file:

```json
{
  "schema_version": 1,
  "model_config": "model.yaml",
  "worker_seed": 12345,
  "scenario_id": 1
}
```

Create `selection.json` (paths relative to the selection file):

```json
{
  "schema_version": 3,
  "backend": "native",
  "component_manifest": "startup.json",
  "ensemble": {
    "n_scenarios": 100,
    "n_jobs": 2,
    "checkpoint_dir": "outputs/checkpoints",
    "resume": false
  }
}
```

Run:

```bash
basin-bmp-sim --backend-selection selection.json --coupled-result outputs/ensemble.json
```

For v1 omit `ensemble`; for v2 include only `ensemble.n_scenarios`.
For v3 `checkpoint_dir` is required, `n_jobs` defaults to 1 (range 1–64),
and `resume` defaults to false. Declare external or otherwise unrecognized
scientific assets in `ensemble.additional_input_files` (paths relative to the
selection file). Use a unique, initially empty checkpoint directory and keep
all output destinations outside that directory and away from inputs. See
[run integrity](run_integrity.md) for the verified-resume policy. Changing
worker count alone does not change realization identity. The parallel pool
uses spawned processes. Each realization initializes fresh components.

Selected mode rejects a positional native YAML and native-only `--seed`,
`--outputs` and `--scenario-replay-dir` overrides. Manifests establish identity.
Startup `replay_file` is valid for a single realization only; it is rejected
for ensembles. Relative replay paths resolve from the startup manifest.

## External backend implementation

Select `backend: "external"` in JSON, supply an importable
`external_factory` of the form `package.module:callable` and optionally
`backend_options` and `required_features`. For example, a reference adapter
uses `"external_factory": "reference_backend.annual_linear:make_backend"`
and `"backend_options": {"domain_file": "reference_domain.json"}`. That
factory resolves its domain file relative to the model YAML, not the selection
file. It requires its own validated domain arrays and is an interoperability
example, not calibrated watershed science. The native generator still requires
its own complete valid model YAML. External factory code is trusted executable
Python, not sandboxed.

The public factory signature is `factory(*, startup, options)`, returning
`ExternalBackendBundle(domain, backend, capabilities)` from
`basin_bmp_sim.interfaces.backend_capabilities`. Construct a fresh
`AnnualModelDomain` and backend for each invocation. The protocol in
`basin_bmp_sim.interfaces.annual_model_contract` requires:

- `initialize(rng)` — establish a new annual baseline;
- `snapshot()` — return `AnnualLoadSnapshot` with baseline/current rates and
  cumulative signed delivered outlet change;
- `apply_bmp(placement, scenario_id, rng)` — apply one validated placement and
  return recovery gains;
- `complete_bmp(cost_usd)` — complete accounting and return response metadata;
- `finalize()` — release realization resources.

Use the supplied RNG, not an uncoordinated one. The capability declaration
must match the ordered domain pollutants/pathways, support all configured CPS
codes, and include `signed_efficiency` and `multi_parcel_treatment`. Add
`afo_recovery` and/or `upstream_routing` when required by the application;
capabilities are scientific assertions by the provider. The runtime checks
contract versions, numeric types, units, dimensions and domain/index identity;
it cannot verify the science. Do not bypass capability checks to force a run.
See `src/reference_backend/annual_linear.py` for a complete independent
implementation and `tests/test_phase19_public_interoperability.py` for
integration examples.

## Public transaction and version contract

The frozen installed JSON `public_contract_v1.json` under
`basin_bmp_sim/interfaces/bmi/` specifies the four roles: `annual_model`,
`live_generator`, `recorded_scenario`, and `monte_carlo_driver`. The numeric
exchange schema is 2; the project lifecycle extension is 1. The BMI time
coordinate is a logical placement/scenario count (`none`), not elapsed years.
Grids are virtual one-dimensional index spaces, not geographic coordinates.
Use the ordered, hashed index manifest rather than assuming array order.

The coupler validates lifecycle, exchange and domain contracts before drawing
placements. It initializes the model before the generator, transfers physical domain
arrays, and calls generator `accept_domain()`. The model RNG state is
transferred to the generator before each placement. Each placement then
proceeds as follows:

1. Generator `update()` realizes the pending placement; transfer placement and
   RNG state to the model.
2. Model `update()` evaluates the scientific response; transfer recovery gains
   and RNG state to the generator.
3. Generator `complete_pending()` realizes cost; transfer cost and RNG state
   to the model.
4. Model `complete_pending()` publishes the completed response and updated
   output arrays. A cost write before scientific update is invalid.
5. Repeat until the stopping policy or exhaustion; generator
   `export_replay(seed)` publishes complete scenario JSON in
   `scenario__replay_utf8` without sampling additional draws. Finalize both
   components.

`AnnualWatershedBmi` implements the common model-side transaction; the native
and external adapters supply science-specific hooks. The lifecycle methods
above are project extensions, not CSDMS standard BMI methods. Do not edit the
frozen contract snapshot simply to make a failing test pass; changes to
published units, ordering, meanings or lifecycle need versioned migration.

## Result identity and replay

Single-result JSON records the actual ordered index domain, scenario identity,
seed, baseline/current rates, signed outlet reduction, BMP records, trajectories
and the replay definition. Arrays are row-major `[parcel, pollutant]` for
rates (kg ha^-1 yr^-1) and `[pollutant, outlet]` for mass (kg in the modeled
annual period). The ensemble schema 2 adds `scenario_summaries`, `scenarios`
and `statistics`, with mean, population SD, min, max, p05, median and p95
(linearly interpolated percentiles). Signed removal is not clipped. The
ensemble is published only after all records pass validation. Version 3
streams full records from checkpoints during assembly, but retains numeric
arrays for exact statistics; it is not constant-memory aggregation.

The native driver uses 32-bit child-state seeds, selected v1 uses the startup
seed directly, and selected v2/v3 use `numpy-seedsequence-spawn-uint64-v1`.
IDs begin at the startup scenario ID. Equal root seeds across different paths
do not guarantee equal realizations. See [reproducibility](reproducibility_validation.md).

Export replay files from a completed selected ensemble:

```bash
python -m basin_bmp_sim.execution.ensemble_runner outputs/ensemble.json outputs/replays
```

Use a v1 selection with a startup manifest containing the original scenario
ID, worker seed, model YAML and `replay_file`. Preserve the provider and
scientific input assumptions. Replay restores recorded BMP realizations, not
arbitrary baseline scientific state. Cross-model replay is not guaranteed.

## Technical acceptance

```bash
python -m basin_bmp_sim.interfaces.bmi.public_contract --show
python -m basin_bmp_sim.verification.acceptance selection_v1.json acceptance.json
```

See [release verification](release_verification.md) for the version-4 evidence
contract, tests and platform runs. Software conformance checks do not establish
scientific validity or external standards endorsement. For analysis of completed ensembles, see
[decision support](ensemble_analysis.md).
