# Developer verification

[Documentation index](index.md)

## Core workflow

Install the core and test tooling with `python -m pip install -e ".[dev]"`. From the repository root:

```bash
python -m pytest tests/test_standalone_generation.py tests/test_geopackage_generation.py tests/test_inventory_evaluation.py tests/test_uncertainty_experiment.py tests/test_inventory_decisions.py tests/test_model_independent_core.py
python -m pytest scripts/test_documentation.py -k independent
```

The independent workflow tests use synthetic data and include an import-boundary test that blocks optional native dependencies. The independent documentation checks run the shipped tutorial configurations. They are opt-in because they use repository example files.

For package verification, build a wheel (`python -m pip wheel --no-deps -w dist .`), install the resulting wheel in a separate environment, and verify `basin-bmp-generate --help`, `basin-bmp-evaluate --help` and `basin-bmp-analyze --help` and `basin-bmp-stream --help`. Also verify `basin-bmp-run --help` and `basin-bmp-report --help`. Run the tutorial in that environment. An import-boundary test is not a substitute for an actual clean-environment installation.

## Entire framework

Install `python -m pip install -e ".[native,dev,bmi]"` and run:

```bash
python -m pytest tests
python -m pytest scripts/test_documentation.py
```

The documentation checks intentionally depend on the example files and must not be added to the ordinary test suite. The fixed-inventory annual evaluator tests use synthetic inputs and generated GeoPackages to exercise both bundled formulations with the same inventory, including AFO source targeting, signed recovery changes, and controlled equivalence to coupled scientific responses. The following separate opt-in test exercises representative annual model inputs on the distributed East Fork landscape:

```bash
python -m pytest scripts/test_water_quality_integration.py
```

It checks finite paired outlet predictions for fixed inventories in statistical, PLET/RUSLE, and all three supported AFO configurations. It also executes the complete [East Fork water-quality planning tutorial](../examples/east_fork/readme.md), including matching retained scalar records and aggregate outcomes across the decoupled/streaming paths and comparing two streamed strategies. This is a small smoke experiment, not a full-size ensemble or scientific validation. For annual BMI contract, real-data, portability, release-evidence and full-package checks, see [annual release verification](bundled_models/release_verification.md). Preserve numerical regression fixtures when modifying code without intending scientific changes.

The software-check package is `basin_bmp_sim.verification`. Its annual
acceptance, portability and release-gate reports use schema version 4. Older
release evidence must be regenerated for the current source; completed
scientific study outputs retain their existing schemas and remain reportable.
See the [report migration instructions](bundled_models/release_verification.md#verification-report-migration).

## Scientific validation and release considerations

A passing test suite establishes tested software behavior, not the empirical accuracy of an evaluator. Verify each model's scientific assumptions, input data, units, spatial representation, performance distributions and response calculations independently. The included independent demonstration is synthetic and does not validate hydrology. Compare results and RNG behavior for scientifically equivalent experiments before release. Real independent model integration and cross-platform annual BMI evidence are separate tasks. The package metadata and repository license both identify MIT. Verify the license file is included in the wheel before distribution.

The opt-in GitHub Actions dependency verification workflow tests Python 3.10/pandas 2.2 and Python 3.12/pandas 2.3 on Linux and Windows with native, development and BMI dependencies. Run it from the Actions tab before release; a workflow definition alone is not evidence that every combination passes.

Verify `basin-bmp-stream --help` and the [streaming workflow](streaming_execution.md) against serial, parallel and resumed runs. Benchmark large representative water-quality ensembles before claiming throughput or memory performance.

For representative scaling tests, copy the East Fork strategy and evaluation YAMLs alongside the originals, remove `experiment.inventory_ids`, select a manageable number of inventories/parameter sets/repetitions, and run summary retention with a fixed batch size. Record elapsed time, peak memory (including workers where applicable), SQLite size and total output size, model formulation, environment and counts. Repeat with a different worker count and verify the same results. Do not extrapolate a short illustrative workload to a large scientific ensemble.
