# Developer verification

[Documentation index](index.md)

## Core workflow

Install the framework, plotting and test dependencies with
`python -m pip install -e ".[dev,reporting]"`. From the repository root:

```bash
python -m pytest tests/test_standalone_generation.py tests/test_geopackage_generation.py tests/test_inventory_evaluation.py tests/test_uncertainty_experiment.py tests/test_inventory_decisions.py tests/test_model_independent_core.py tests/test_phase60_verification.py
python -m pytest scripts/test_documentation.py -k independent
```

The independent workflow tests use synthetic data. They exercise the public
inventory evaluator contract, signed metric results, reproducible random
streams, declared input identity and the separation from optional native
scientific dependencies. The verification tests run real spawned processes,
compare retained results and summaries, resume completed studies and generate
reports. They also reject state leakage, obsolete evidence and inconsistent
source identities. The documentation checks run shipped tutorial inputs and
remain separate from the ordinary test suite.

The evaluator interface is a factory accepting `(parameters, input_files)`
that returns a callable accepting `(inventory, rng)`. Resource-owning
evaluators may provide `close()`, and attributed trajectories require the
optional attribution method. Verification uses this same interface; it does
not add a separate execution lifecycle. See [model integration](model_integration.md).

## Collect a small, actual workflow check

The shipped independent study is suitable for a quick software check:

```bash
python -m basin_bmp_sim.verification.local_verification examples/independent/study.yaml evidence --workers 2
```

This command runs the configured study serially and with actual spawned
workers, checks a completed resume, and produces analyses and SVG figures in
temporary output directories. It publishes `evidence/acceptance.json` and
`evidence/linux.json` or `evidence/windows.json` for the host on which it runs.
The example has 12 inventories, three parameter sets and four replicates:
144 scientific evaluations in each serial or parallel run. Acceptance adds
five representative evaluations for each of the three parameter sets. The
evaluator is illustrative and inexpensive; these reports do not validate
watershed hydrology.

The verification command executes the configured workload without reducing
it. Use a deliberately small streaming study for more expensive formulations.
Each strategy must select at least two inventories, and the streaming batch
size must be at least two. At least two spawned workers are required. The
normal study commands remain `basin-bmp-run` and `basin-bmp-report`; verification
is a separate developer operation.

Acceptance, portability and release-gate evidence use schema version **5**.
Earlier evidence must be regenerated against the current source and inputs.
The gate remains pending until matching reports from actual Windows and Linux
runs are available. See the [release evidence guide](bundled_models/release_verification.md)
for separate commands, exact scope, identity rules and migration instructions.

## Entire framework

Install the bundled formulation dependencies with
`python -m pip install -e ".[native,dev]"`, then run:

```bash
python -m pytest tests
python -m pytest scripts/test_documentation.py
```

The annual fixed-inventory evaluator tests use synthetic inputs and generated
GeoPackages. They exercise both bundled model formulations with the same BMP
inventory, including AFO source targeting, signed recovery changes and
controlled equivalence to annual scientific response calculations. Preserve
numerical regression fixtures and RNG behavior when modifying code without
intending scientific changes.

The following separate opt-in integration test exercises the distributed
East Fork landscape:

```bash
python -m pytest scripts/test_water_quality_integration.py
```

It checks finite paired outlet predictions for statistical, PLET/RUSLE and AFO
configurations, then executes the [East Fork tutorial](../examples/east_fork/readme.md).
It compares retained scalar records and aggregate outcomes across decoupled
and streaming workflows. This is a small integration experiment, not a
full-size ensemble or empirical scientific validation.

The opt-in configured-study spawn test is
`tests_cfg/test_study_spawn_integration.py`. Set
`BASIN_BMP_PORTABILITY_STUDY` to the path of a small streaming `study.yaml`,
then run that test. Skipping a test for missing inputs or dependencies does
not provide evidence for its checks.

## Package verification

Build a wheel with `python -m pip wheel --no-deps -w dist .`, install the wheel
and its selected dependencies in a separate environment outside the checkout,
and verify the installed commands:

```bash
basin-bmp-run --help
basin-bmp-report --help
basin-bmp-generate --help
basin-bmp-evaluate --help
basin-bmp-analyze --help
basin-bmp-stream --help
basin-bmp-plot --help
```

Copy the independent example inputs into that environment and run the two
primary commands. Confirm the wheel includes the callable reference evaluator,
the bundled manure-excretion reference CSV and the MIT license. An
import-boundary unit test is not a substitute for an installed-wheel check.

## Scientific validation and release considerations

Passing software tests establishes the behavior covered by those tests. Each
model formulation still requires independent evaluation of its assumptions,
input data, units, spatial representation, performance distributions and
response calculations. A matching metric declaration or reproducible number
does not establish empirical accuracy. Review actual independent evaluator
integrations and corroborate the provenance of local release reports.

The optional dependency-verification workflow runs selected Python/pandas
combinations on Linux and Windows. Run it from the Actions tab before release
when hosted checks are desired; the presence of its definition does not mean
that every combination has passed. Local Windows and Linux evidence can be
collected without hosted CI.

For scaling tests, copy a complete East Fork parameterization directory so
relative input paths remain intact. In the copy, choose explicit inventory,
parameter-set and replicate counts; remove or revise `experiment.inventory_ids`
if it would restrict the intended workload. Run summary retention with a fixed
batch size. Record elapsed time, peak memory including workers, SQLite size,
total output size, formulation, environment and counts. Repeat with a different
worker count and compare results. Do not extrapolate the small illustrative
verification workload to large scientific ensembles.
