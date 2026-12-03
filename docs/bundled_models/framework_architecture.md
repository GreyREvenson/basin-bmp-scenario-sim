# Coupled annual model architecture

[Framework architecture](../framework_architecture.md) | [Bundled model index](index.md)

This reference describes the feedback-dependent annual BMI execution path, not the independent evaluation contract.

## Responsibilities and execution flow

```mermaid
flowchart TD
    C[Configuration and input files] --> L[Load, normalize, validate]
    L --> P[Prepare deterministic parcel and BMP lookups]
    P --> D[Monte Carlo driver / selected-backend ensemble]
    D --> W[Annual watershed-model BMI]
    D --> G[Stochastic generator BMI]
    G -->|Placement, efficiencies, design| W
    W -->|Physical domain, AFO recovery, RNG state| G
    G -->|Realized cost and RNG state| W
    W --> R[Results and accounting]
    G --> S["Saved record of a coupled run"]
    R --> A[Ensemble analysis of completed model-neutral results]
```

The arrows illustrate responsibilities and exchanged information, not the exact
ordering of every BMI call. In the native path, the generator and watershed
model are coupled through public BMI numeric arrays; the driver also accesses
native scientific diagnostics to write its detailed outputs. A selected
external backend instead implements the model-neutral annual contract. Both
routes represent annual scenarios rather than a continuous time series.

| Package (`src/basin_bmp_sim/`) | Responsibility |
|---|---|
| `config/` | File loading, normalization, scope resolution, schema and cross-table validation |
| `domain/`, `common/` | Parcel relationships, parameter domains, shared numerical validation, distributions, units and I/O primitives |
| `implementation/` | Placement eligibility, design, stochastic sampling, costs, stopping policy and replay |
| `bmp/` | BMP practice definitions, response selection and scientific response algorithms |
| `science/` | Deterministic input preparation, annual scientific state, model formulations, AFOs, routing and accounting |
| `interfaces/` | BMI adapters, numerical exchange, startup manifests, lifecycle, model-neutral backend contracts |
| `execution/` | CLI, Monte Carlo and BMI orchestration, ensemble execution, checkpointing, output safety and provenance |
| `analysis/reporting/` | All figure renderers, including annual trajectory, comparison and uncertainty graphics |
| `analysis/` | Decision support and post-processing of completed model-neutral ensembles |
| `analysis/annual/bmp_summaries.py` | Numerical per-practice and pollutant summaries of native annual results |
| `outputs/annual_trajectories.py` | Validation, collection, reading and writing of persisted annual trajectories |
| `verification/` | Contract acceptance, portability and release-evidence checks |

`src/reference_backend/` is an independent reference backend for exercising
interoperability; it is not a replacement scientific formulation or evidence
of scientific equivalence.

The model-formulation registry, method-plan builder and annual assembly code
share `science/formulations/`. Statistical and PLET/RUSLE baseline construction
live in `statistical.py` and `plet_rusle.py`; `annual_realization.py` coordinates
the selected methods. Reusable process calculations remain in the other
scientific packages.

The reporting and verification source moves preserve scientific calculations
and completed-run output formats. Verification reports now use schema version
4 with scope names identifying their annual BMI checks. Older release evidence
must be regenerated for the current source; it is not evidence that the
planned direct-call replacement has been verified. See
[release verification](release_verification.md) and the
[import migration table](../terminology.md#python-import-changes-and-compatibility).

## Saved records and replay

In a **coupled run**, implementation selection and scientific evaluation proceed
together, one BMP at a time, and may use scientific feedback. A **saved record
of a coupled run** stores its realized choices and placement-specific scientific
draws. Its internal Python types are `CoupledReplayRecord` and
`CoupledPlacementRecord` in `implementation.coupled_replay`.

**Replay** means reproducing the run with those recorded choices and response
draws, together with its original scientific inputs, configuration and seeds.
The record is not a complete scientific-state snapshot: baseline sampling still
depends on the original inputs and seed. A physical BMP inventory instead
describes the implementations without scientific response draws, so it can be
evaluated under other model formulations. See the [terminology
reference](../terminology.md#what-is-a-coupled-replay-record).

The existing version-1 replay JSON, `scenario_id`, native output filenames and
BMI exchange names are retained. The internal class rename introduces no new
configuration file or command.

## Input preparation and state ownership

1. `config.loading.load_and_validate_all` reads the source files, including
   explicit `bmp_sel` weights, and resolves/validates inputs.
2. `science.prepared_inputs.PreparedModelInputs` builds deterministic lookup
   structures from the loaded bundle. It has no RNG or stochastic methods.
   It preserves explicit selection row order; when no explicit selection is
   configured it derives deterministic cost-based or equal weights.
3. `science.model_context.ScenarioModelContext` consumes explicitly identified
   fields from the prepared worker payload and owns a worker RNG. Input
   tables and lookup structures are treated as read-only (not deeply frozen);
   the annual model creates its mutable realization state at initialization.
4. `implementation.coupled_context.CoupledImplementationContext` owns a detached copy of
   the generator inputs and its own RNG. It does not copy scientific load
   arrays. The BMI domain and versioned RNG-state exchanges preserve the
   established native draw order across the separate components.
5. `science.formulations.annual_realization.AnnualModelRealization` applies
   a method plan, establishes baseline loads and processes each BMP against
   the remaining loads. It owns baseline/current totals; the native adapter
   holds a pending scientific response until cost is supplied. The context
   carries pathway arrays and AFO bookkeeping for scientific kernels. In PLET
   the context and `LoadState` reference the same current pathway array; the
   baseline snapshot is separate. Groundwater loads belong to the subsurface
   pathway, not a separate protected-groundwater array. Initialization uses
   the full ordered hydrologic domain rather than the BMP-eligible subset.

Generic distribution validation is implemented in
`domain.statistics_validation`; scalar and tabular input forms use the same
numeric rules. The AFO input loader (`science.afo.inputs.load_afo_inputs`) also
prepares canonical sampling records before creating worker payloads. Named
fixed values are scalars, prefixed distributions are canonical statistics
mappings, and missing optional parameters are omitted. Excretion overrides
and concentration increments contain normalized statistics; reference rates
retain their optional shared-draw identifiers. Workers no longer reparse the
wide AFO input columns or revalidate their distribution definitions on each
draw. Runtime physical checks, sampled receiving-field eligibility/capacity,
and per-realization shared-draw caches remain necessary. The scientific
methods do not need to import the driver to use these utilities.

## Annual BMI exchange lifecycle

`interfaces/bmi/annual_watershed_bmi.py` owns the common numerical transaction
used by the native and external watershed adapters: initial exchange buffers,
complete placement transfer, scenario ID validation, RNG state transfer,
logical time advancement, cost validation, and completion publication. The
adapters retain their distinct scientific initialization, placement decoding,
response computation and snapshot publication. An external backend need not
import the native scientific context. The native Python placement convenience
methods remain supported; the production coupler uses the numeric exchange.


The scientific formulation registry remains the approval boundary. The method
plan binds the baseline and BMP response implementations at initialization;
individual placements select a bound response by practice family instead of
resolving the scientific registry again. The registries are retained because
they support reviewed alternative implementations, not arbitrary YAML mixes.

## Run integrity and output ownership

The native CLI and the full native driver (including `MonteCarloDriverBmi`)
require a fresh output directory. `execution.output_safety` protects known
input paths and reserves the native directory with `run_manifest.json`. The
manifest inventories scientific output files and reports incomplete, partial,
or complete execution. The CLI checks the directory before opening its log;
programmatic driver callers may already have opened the driver log. Plots made
by the CLI after the scientific run are not part of the scientific inventory.
No old results are automatically deleted.

Selected-backend execution validates all known input and output paths before
launching work, including the complete checkpoint namespace. Version-3
selection checkpoint metadata uses envelope schema 3. It binds saved records
to scientific input contents, framework source/data hashes, and runtime
versions. A persistent verification marker blocks reuse of checkpoints after
a detected change, unreadable input during verification, or unverified hard
interruption. Ordinary worker exceptions remain resumable if verification
succeeds. See [run integrity](run_integrity.md) for operational rules and limitations.

## Running and extending the framework

- Native execution: `basin-bmp-sim config.yaml` (or
  `python -m basin_bmp_sim.execution.cli config.yaml`). Native output includes
  detailed Parquet tables and replay JSON; see [input/output reference](input_output_reference.md).
- Selected backend execution: `basin-bmp-sim --backend-selection selection.json
  --coupled-result results.json`. This path supports annual BMI backends and
  model-neutral JSON results. See [backend/BMI guide](backend_bmi.md).
- Public BMI contract: see `interfaces/bmi/public_contract_v1.json` and
  [backend/BMI guide](backend_bmi.md). A
  compatible interface does not establish scientific validity.
- Scientific extensions: use the approved formulation/method registries in
  `science/formulations/`, `science/process_method_registry.py` and
  `bmp/response_method_registry.py`. Preserve required-input and capability
  validation, units, indexing, signed mass accounting and reproducibility.

The public CLI and versioned exchange schemas are distinct from private
Python implementation details. Internal `_` helpers should be imported from
canonical owners in repository tests rather than reexported by the driver.
