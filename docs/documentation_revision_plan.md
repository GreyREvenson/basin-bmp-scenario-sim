# Documentation revision and release checklist

[Documentation index](index.md) | [Framework architecture](framework_architecture.md)

## Phase 37 disposition

The maintained guides are now organized by reader task rather than by
refactoring phase. The original phase records are preserved under
[development history](history/index.md) and marked historical. The code,
scientific input files, output schemas, public contracts and numerical golden
fixtures are unchanged by this documentation revision.

| Area | Maintained reference and revision |
|---|---|
| User entry point | README and East Fork example guide; real configuration names, output directory requirements, installation and small-run API |
| Model science | Model overview, statistical and PLET/RUSLE guides, BMP simulation; equation owners, hydrologic domain, pathway and delivery distinctions |
| AFO | Existing detailed scientific references retained; corrected canonical implementation and reference-file paths, checked example hydrology schema and removed obsolete feedlot-runoff-input claim |
| Input/output | Configuration, distributions, input/output reference and connectivity utility; approved formulations, prepared distribution records, conditional AFO outputs and replay, missing legacy migration asset noted |
| Framework and BMI | Current architecture plus a maintained backend guide; versioned lifecycle, capability checks, selection and result schemas, independent model interface, distinct seed policies |
| Decision support | One maintained guide for target attainment, strategy comparison, uncertainty, sensitivity and recorded realization traces |
| Reproducibility | Scientific validation and run-integrity guide; source fingerprints, resume eligibility and output ownership |
| Development and release | Contributor guidance and release verification; contract tests and separate cross-platform evidence |

## Verification performed for this revision

- Local Markdown link and archive checks, plus configuration validation and
  input-file existence checks for all eight bundled East Fork YAML files.
  Run these separately with `python -m pytest scripts/test_documentation.py`
  to preserve the ordinary test suite's independence from repository data.
- Targeted public BMI, independent backend interoperability, and run-integrity
  regression tests. The initial combined run passed 42 tests.
- PLET annual runoff, infiltration, sediment and concentration-load equations
  checked against their current scientific kernels and defaults. Existing AFO
  and BMP scientific references retained rather than replacing their detailed
  assumptions and source citations with shorter generic descriptions.
- The concentration-increment AFO example successfully loaded and validated
  its actual geospatial inputs. A subsequent full watershed input-load check
  exceeded the execution time available; not all examples have been run.
- The `--east-fork` legacy migration option requires a reference CSV not
  present in the checkout. The maintained connectivity guide documents this
  limitation; the data and utility implementation have not been changed.

## Remaining release checks (Phase 38)

- Run the full regression suite, numerical goldens and replay/serial-parallel
  comparisons in a clean, fully provisioned environment. This documentation
  phase did not repeat the full suite; Parquet and Excel dependencies were
  unavailable in the review environment.
- Exercise representative native and selected-backend example simulations and
  verify the actual generated file inventories and columns, including all AFO
  modes and structural BMPs. Run the optional real-config tests and resolve any
  discrepancies found in the documentation or source. Verify optional utility
  commands with installed WhiteboxTools and locally available source data.
- Review remaining public docstrings, script help and any schema details not
  individually exercised by this revision. The documentation consolidation is
  not a claim of exhaustive empirical scientific validation or external-source
  citation verification.
- Collect actual Windows/Linux portability reports with `bmipy` and an
  independent scientifically appropriate external backend when making an
  architecture-certification claim. Review technical compatibility separately
  from scientific calibration and validation.
- Reconcile new findings before merging. Keep the maintained guides up to date
  with any final corrections and preserve historical phase records as audit
  history rather than operational instructions.

## Phase 38 audit disposition

The release audit corrected native output reservation with real logging,
read-only SQLite connection lifetime and WAL provenance, and release evidence
binding to current framework source. The package architecture test now rejects
legacy source-bearing directories but tolerates ignored bytecode remnants.
The runtime wheel no longer depends on pytest; use the `dev` extra for tests.
See the [release verification guide](release_verification.md) for commands.

Full release verification remains conditional on provisioned dependency and
platform tests, representative real watershed runs, review of the package
license declaration, and scientific review. No empirical validation or official
BMI certification is claimed by the release audit.
