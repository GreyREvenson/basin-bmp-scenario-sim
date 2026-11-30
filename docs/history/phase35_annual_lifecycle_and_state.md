# Phase 35: Annual lifecycle and scientific state simplification

> Historical development record. It describes the implementation at that phase, not the current API. See the [current documentation index](../index.md).


[Current framework architecture](../framework_architecture.md) | [Documentation revision plan](../documentation_revision_plan.md)

This phase removes duplicated logic rather than consolidating unrelated components.

- Native and external annual watershed BMI adapters now share one numerical
  placement/cost/RNG transaction. Their scientific computations, domain handling,
  native placement extension and external backend contract remain distinct.
  External initialization reads and validates the baseline snapshot once. A
  completed response cannot be completed again if publication subsequently fails;
  callers must abort a failed scientific transaction rather than resume it.
- PLET initialization requires the complete `parcel_ids` domain. Internal callers
  must not substitute `parcel_selection_ids`. The latter can exclude parcels
  needed for runoff, drainage and delivery. Remove the unused `has_rusle` flag
  and the always-zero protected-groundwater arrays from `LoadState`, along with
  the obsolete extra groundwater term in total-load accounting. Groundwater
  remains explicitly represented by the subsurface pathway; a BMP with zero
  subsurface efficiency leaves that pathway unchanged. Treated mass continues
  to describe the full load within the treatment boundary, even for pathways
  with zero efficiency. The old direct-call-only protected array is no longer
  supported. No configured model input or output schema changes.
- The annual model requires a resolved method plan. Approved BMP response
  implementations are bound once per realization; there is no per-placement
  registry lookup or obsolete response dispatch helper. Keep the actual runtime
  process/response registries and approved formulation combinations because they
  provide tested extension points. Remove duplicate validation and discarded
  baseline array allocations. No scientific equations or RNG draw order change.

The native context still carries the pathway state and AFO bookkeeping used by
scientific kernels; the annual realization owns total loads and baseline
snapshots. A broader rewrite into another hierarchy of state classes is not
justified by current evidence. Phase 36 addresses checkpoint integrity and output
management. Phase 37 reconciles all active documentation against the final
implementation before Phase 38 verification.

Regression coverage: `tests/test_phase35_annual_lifecycle.py` checks shared
transaction guards, snapshot ownership, method binding, and PLET pathway state.
Existing scientific golden/replay and public BMI contract tests remain in place.
