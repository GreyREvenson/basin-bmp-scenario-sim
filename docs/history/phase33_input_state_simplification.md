# Phase 33: Simplify prepared inputs, worker state and validation

> Historical development record. It describes the implementation at that phase, not the current API. See the [current documentation index](../index.md).


[Current architecture](../framework_architecture.md) | [Documentation completion plan](../documentation_revision_plan.md)

- Prepared inputs are deterministic lookup data, no longer a sampling context
  with its own unused RNG or output-directory state. The native `Model` driver
  retains its existing constructor and `run_all_scenarios` entry point.
- Load and validate explicit BMP-selection CSVs with the other input files in
  `config.loading`. The normalized table is stored as `bmp_selection_table` in
  the loaded data bundle. Preserve the previous CSV order and normalization,
  including the precedence over cost-based or equal weights. Direct Python
  callers with an explicit `bmp_sel` must supply that validated table; no file
  loading fallback is performed during preparation.
- The worker context reads explicit fields, rather than setting every key in
  the payload as an instance attribute. Configuration, logger and RNG cannot
  be injected or replaced by a payload. Unknown metadata cannot install
  methods or realization state. Unneeded duplicate config/seed/average-geometry
  entries are no longer included in the standard worker payload.
- The driver imports only what it actually uses. The historical
  `_ScenarioContext` alias and unused scientific reexports are removed; tests
  import scientific functions from their canonical owners. The public CLI and
  BMI/replay wire contracts are unchanged.
- Scalar named-statistic validation (used by AFO parameters) and table-row
  validation use a shared canonical numeric validator without constructing a
  temporary DataFrame per named scalar. Existing bounds and error checks are
  preserved. This does not yet precompute all AFO distribution records; that
  would be a further targeted input-preparation change.
- Declare the already-used `joblib` runtime dependency.

## Remaining simplification

Assess a direct prepared-input-to-generator startup path, clarify the remaining
mutable state split between `AnnualModelRealization` and the worker context,
normalize AFO sampling records at the loading boundary without introducing a
second schema or changing draw order, and consolidate lifecycle or formulation
abstractions only where demonstrably redundant. Separate checkpoint/output
integrity corrections from structural changes. Complete the dedicated
[documentation revision](../documentation_revision_plan.md) before release.

## Verification

Run `python -m pytest tests` in the complete development environment. New
regression checks cover protected worker fields, deterministic preparation,
explicit probability order and precedence, canonical numeric validation and
canonical driver imports. Existing golden fixtures are unmodified. The full
suite in the patch-development environment had 1,126 passing tests, 1 skip
and 20 failures attributable to missing `pyarrow` and `python-calamine`. The
additional file-ingestion integration test, added afterward, also passed.
Run the complete suite with all declared dependencies before merging.
