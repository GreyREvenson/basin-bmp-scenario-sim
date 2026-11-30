# Developer verification and release evidence

[Documentation index](index.md) | [Framework architecture](framework_architecture.md)

## Local regression and contract checks

Install the development dependencies into the active environment with
`python -m pip install -e ".[native,dev]"`. The runtime distribution does not require
pytest.
Use the optional BMI dependency for abstract-method checks. From the root:

```bash
python -m pytest tests
python -m basin_bmp_sim.interfaces.bmi.public_contract
python -m pytest tests/test_phase21_bmi_public_contract.py tests/test_phase19_public_interoperability.py
```

## Documentation and bundled configuration checks

Run these opt-in checks from the repository root separately from the ordinary
regression suite:

```bash
python -m pytest scripts/test_documentation.py
```

They check local documentation links, historical note organization, and bundled
configuration validity and input-file existence. They intentionally depend on
repository example data, so they are not collected by `python -m pytest tests`.
They do not run complete watershed simulations.

## Scientific and integration regression checks

Preserve numerical golden fixtures and RNG draw order during behavior-preserving
refactors. Review changes to annual hydrology, BMP response, mass ledgers,
pathway accounting, and outlet reductions independently of interface tests.
The repository also has `tests_cfg/` for configuration/integration tests;
run an optional real-config smoke test with:

```bash
python -m pytest tests_cfg/test_user_config_integration.py --model-config examples/east_fork/inputs/config/east_fork_afo_mass_demo.yaml
```

For real spawned-process tests set `BASIN_BMP_BMI_SPAWN_SELECTION` to a
selection JSON and run `tests_cfg/test_bmi_spawn_integration.py` with `bmipy`
installed. A passing unit suite does not
establish empirical accuracy or platform portability. Optional tests skipped
for missing dependencies are not evidence of conformance.

The local certification workflow requires a file-backed independent external
backend and real Windows and Linux spawned-process runs. The bundled linear
reference backend demonstrates interoperability only. The release gate checks
technical evidence, not scientific calibration or official BMI certification.

## Collect evidence without hosted CI

Install the optional requirements in the relevant environment:

```bash
python -m pip install -e ".[native,dev,bmi]"
```

Prepare a **schema version 1**, single-scenario `selection.json` with
`backend: external`, an importable `external_factory`, and a startup manifest
without a replay file. Pass each backend-specific scientific data file with
`--input-file` (paths relative to the selection JSON). Run on **Windows**:

```bash
python -m basin_bmp_sim.certification.local_certification selection.json evidence --input-file backend_domain.json --n-scenarios 2 --n-jobs 2
```

It writes `evidence/acceptance.json` and `evidence/windows.json` only after
acceptance, serial, spawned-process, and resume checks succeed. The first
platform will return `pending_evidence` until the other platform is checked.

Copy the same project configuration and scientific inputs to **Linux**, copy
`windows.json` into the Linux `evidence` directory, then run the **same** command.
That creates `evidence/linux.json` and checks that all evidence refers to the
same configuration, backend, framework source and bundled data. Acceptance,
portability and release-gate evidence now use schema 3. Earlier reports must
be regenerated even if the public BMI contract is unchanged. Framework text
source hashes normalize CRLF to LF; scientific input and external factory
file hashes still require identical bytes. SHA-256 identity hashes exclude
machine-specific absolute scientific input paths. Alternatively,
collect the reports separately and combine them afterward.

Run the existing release gate using all three files:

```bash
python -m basin_bmp_sim.certification.release_gate --acceptance evidence/acceptance.json --windows evidence/windows.json --linux evidence/linux.json --report evidence/readiness.json --require-ready
```

A complete result is `ready_for_architecture_release_review`, **not** CSDMS
certification or scientific validation of the external model. Reviewers must
corroborate the unsigned JSON reports and platform runs independently.

## Diagnostic runs and safeguards

`--without-bmipy` runs the process checks without the official BMI check, but
reports `pending_official_bmipy` and **cannot** qualify for the release gate.
Use it only for diagnosing multiprocessing or environment issues.

The command refuses a native selection, replay startup, non-supported operating
system, unlisted backend asset, or a zero/one-worker "parallel" run. If scientific
inputs change or spawned workers fail, existing evidence files remain unchanged.
Before writing, it checks the new acceptance and portability reports against
the external model source, scientific content identity, and any existing
opposite-OS report, rejecting stale or incompatible reports. Files are
atomically replaced individually after validation, not as one transactional
multi-file commit; an unexpected OS crash between writes can still leave a
partial bundle, which the release gate must validate again.

For a small scientific case, the two-worker execution can still be expensive;
this command intentionally does **not** substitute mocked workers for release
evidence. The ordinary unit tests mock the collection orchestration, while the
actual certificate must be generated by running the selected model on each host.

## Package verification

From a fully provisioned environment, build a wheel and install it into a
separate environment (outside the repository). Verify the packaged reference
CSV, public contract JSON, reference backend and installed console command:

```bash
python -m pip wheel --no-deps -w dist .
python -m pip install "dist/basin_bmp_sim-0.1.0-py3-none-any.whl[native]"
python -m basin_bmp_sim.interfaces.bmi.public_contract
basin-bmp-sim --help
```

The version in the wheel filename should match the version being reviewed.

## Evidence still required

- Reconcile the package license metadata (`Apache-2.0`) with the MIT license
  in the repository and contributor policy, with the maintainer before release.
- Collect **real** Windows and Linux reports with `bmipy` installed.
- Review their consistency, the backend's actual scientific comparability and
  any integration failures; independently corroborate report provenance.
- Check whether untracked backend assets, transitive Python dependency versions,
  and native diagnostic gaps need additional policy or tests before release.

Hosted CI is not required for the local architecture review.

The standalone inventory unit and integration tests run with `python -m pytest tests/test_standalone_generation.py`. They use synthetic parcel strategies rather than bundled watershed data.

The independent inventory evaluation contract and CLI tests run with `python -m pytest tests/test_inventory_evaluation.py`. They verify arbitrary signed metrics, paired baseline changes, independent evaluation seeds, strict responses, and hashed input provenance using synthetic strategies and an illustrative evaluator. They do not establish empirical scientific validity.
