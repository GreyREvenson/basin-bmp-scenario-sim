# Developer verification

[Documentation index](index.md)

## Contributor checks

From the repository root, install the bundled scientific, plotting and test
dependencies and run the ordinary regression suite.

```bash
python -m pip install -e ".[native,dev]"
python -m pytest tests
```

For changes limited to the model-independent workflow, these focused checks
also run in a lighter environment. They exercise inventory generation, signed
evaluator results, study execution, reporting and the core import boundary.

```bash
python -m pip install -e ".[dev,reporting]"
python -m pytest tests/test_standalone_generation.py tests/test_inventory_evaluation.py tests/test_study.py tests/test_model_independent_core.py
```

## Examples and documentation

With `.[native,dev]` installed, run the documentation checks explicitly after
changing a guide, command or example.

```bash
python -m pytest scripts/test_documentation.py
```

These checks use the shipped independent example and East Fork inputs. To
exercise the water-quality formulations on the distributed watershed,
including paired outlet predictions and comparisons between decoupled and
streaming results, run the separate integration checks.

```bash
python -m pytest scripts/test_water_quality_integration.py
```

For a user-supplied configuration, the [release evidence guide](bundled_models/release_verification.md#regression-and-configuration-checks)
gives commands for a single annual realization and for a configured streaming
study. Review scientific assumptions, units and calibration separately when a
change affects model predictions.

## Package verification

To check a distributable build, create a wheel from the repository root.

```bash
python -m pip wheel --no-deps -w dist .
```

In a fresh Python environment outside the checkout, install the wheel you
just built. Replace the example wheel path with its actual location. The
`reporting` extra supplies Matplotlib for the report command.

```bash
python -m pip install "/path/to/dist/basin_bmp_sim-0.1.0-py3-none-any.whl[reporting]"
python -m pip check
python -m pip show -f basin-bmp-sim
```

The file listing should include `reference_backend/inventory_demo.py`,
`basin_bmp_sim/data/afo/manure_excretion_reference.csv` and the license.
Copy the checkout's `examples/independent` directory to the same relative
location in a fresh working directory. From there, run the installed commands.

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent
basin-bmp-report outputs/independent
```

Check `outputs/independent/study_manifest.json` and
`outputs/independent/report/report_manifest.json` for completed runs.
The optional [dependency verification workflow](../.github/workflows/dependency-verification.yml)
also exercises the installed core wheel and runs the regression and tutorial
suites across Linux and Windows. Trigger it from the GitHub Actions tab.

## Release evidence

When collecting evidence for architecture release review, run the following
from the repository root on Windows or Linux with `.[dev,reporting]` installed.

```bash
python -m basin_bmp_sim.verification.local_verification examples/independent/study.yaml evidence --workers 2
```

The collector runs evaluator repeatability and cleanup checks, compares
serial and spawned study results, resumes a completed checkpoint and generates
a report. It writes `evidence/acceptance.json` and the host's
`evidence/windows.json` or `evidence/linux.json`. A fresh single-host
collection returns `pending_evidence`. For a two-platform review, collect on
both hosts with the same source and study inputs, then run the gate described
in the [release evidence guide](bundled_models/release_verification.md#combine-windows-and-linux-evidence).

For a scaling experiment, copy a complete East Fork parameterization so
relative paths still resolve. Select the inventory IDs, parameter sets and
replicates for the workload, choose summary retention and fix the batch size.
Compare results across worker counts. Record elapsed time, peak memory
including workers, SQLite size, total output size, formulation, environment
and evaluation counts with each measurement.
