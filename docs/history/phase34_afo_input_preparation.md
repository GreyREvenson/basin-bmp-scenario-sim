# Phase 34: AFO input preparation

> Historical development record. It describes the implementation at that phase, not the current API. See the [current documentation index](../index.md).


[Current framework architecture](../framework_architecture.md) |
[Documentation completion plan](../documentation_revision_plan.md)

The objective is to reduce repeated interpretation and validation of static
AFO inputs in the Monte Carlo hot path, not add another model abstraction.

## Internal contract

- `science.afo.inputs.load_afo_inputs` validates and prepares sampled operation
  field counts, animal counts/days, animal excretion overrides, management
  fractions, concentration increments, feedlot recovery fractions and
  statistical hydrology. The existing relational and physical-domain checks
  remain at this boundary. Statistical receiver capacity is checked once the
  fixed eligible universe is known.
- Named fields use their existing parameter names, with a scalar for a bare
  fixed input and a canonical statistics mapping for prefixed statistics. For
  example, `count_mean=10, count_std=2` becomes `count={"mean": 10, "sd": 2}`.
  A prefixed `count_value` remains a mapping to retain the original sampling
  path. Absent optional fields are omitted. Excretion overrides always use
  a statistics mapping. Concentration increments use a `statistics` mapping.
- `science.afo.shared._draw` consumes these prepared values and checks the
  realized physical domain; it does not call the input validator. Reference
  excretion statistics are already normalized, so sampling passes only the
  numeric statistics to the sampler, while using `sample_group` for sharing.
- The mass-based worker replaces the prepared animal count with the realized
  scalar in a worker-local copy, preserving the single count used for both
  feedlot density and excretion. Statistical hydrology inheritance still
  shares the same prepared row object and the realization draw cache.

No new wrapper classes, compatibility aliases, external input fields or BMI
variables are introduced. Code that manually constructs the internal payload
(e.g. unit tests) must use the prepared representation, not raw table rows.
The source input file formats, algorithms, default values, draw order, output
columns and scientific equations are unchanged.

## Regression evidence

`tests/golden/phase34_afo_preparation.json` was generated from the unmodified
Phase 33 archive using seed 543 and the stochastic fixtures defined in
`tests/test_phase34_afo_preparation.py`. The three cases cover concentration
increments, PLET/RUSLE mass-based export and statistical mass-based export,
with stochastic animal counts, field allocations, management and recovery
parameters, and statistical hydrology as applicable. Tests compare assignments,
loads, source components, ledgers, BMP recovery and the next RNG draw. They
also prohibit raw AFO statistic parsing after loading and retain realized
physical-domain checks. Existing numerical golden fixtures are unmodified.

Run `python -m pytest tests` with the complete declared dependencies.

## Next work

Review remaining scientific-state ownership and native/external component
startup/lifecycle duplication before the separate checkpoint/output integrity
work. Complete the dedicated documentation revision before merging.
