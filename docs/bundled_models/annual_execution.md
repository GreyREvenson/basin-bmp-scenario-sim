# Bundled annual evaluation and execution

[Repository guide](../../readme.md) | [Model formulations](model_overview.md) | [Model integration](../model_integration.md)

The statistical and PLET/RUSLE formulations evaluate annual nutrient and
sediment exports through shared scientific kernels. The primary study workflow
supplies fixed physical inventories to
`basin_bmp_sim.science.annual.evaluator:create_evaluator`. An optional native
workflow generates placements while applying their scientific responses and
retains detailed annual diagnostics and replay records.

Install the annual dependencies with `python -m pip install -e ".[native]"`.
The [East Fork examples](../../examples/east_fork/readme.md) provide complete
inputs for both formulations. Use [study execution](../study_execution.md) for
`basin-bmp-run` and `basin-bmp-report`, and the
[input/output reference](input_output_reference.md) for annual scientific tables.

## Fixed-inventory evaluation

### Compatible physical and scientific inputs

Prepare an annual formulation YAML and a physical inventory whose host and
treated parcel IDs refer to that formulation's hydrologic domain. Scientific
inputs must cover the full modeled landscape, including parcels ineligible
for BMP placement. A subset inventory leaves the other parcels contributing
to baseline and scenario loads.

A supplied complete-landscape fingerprint must match the prepared parcel IDs,
areas, perimeters and drainage links. This verifies those recorded quantities.
Scientific compatibility still requires consistent physical design meanings,
geometry preparation and hydrologic assumptions. The
[physical generation guide](../standalone_generation.md) describes domain
preparation and supported design families.

The annual adapter validates known IDs, configured CPS codes, design families,
treatment dimensions and upstream relationships. It accepts at most one
placement per host parcel and CPS. An infield treatment covers its full host.
Grassed and wetland designs require their native metadata and consistent
fractions, and wetland contributors must be upstream of the host. Wetland
parcel IDs cannot contain commas or surrounding whitespace. Treatments follow
inventory order. Native placement probabilities, budgets and stopping settings
have no role in this evaluation.

### Evaluation configuration

The file-based runners discover scientific assets referenced by
`input_files.model_config`, including spatial domains, outlets, BMP response
inputs, HUC tables and configured AFO inputs. Paths in the formulation YAML
resolve relative to that file, while evaluation asset paths resolve relative
to the evaluation YAML. Discovered and explicitly declared files are
fingerprinted and protected against output overlap. Fixed-inventory evaluation
omits native cost, selection and AFO cost-dimension tables. A direct Python call
to `create_evaluator` must supply the resolved scientific assets itself.

This example assumes a formulation with only TN and an outlet named `O1`.

```yaml
schema_version: 1
evaluation_base_seed: 901
factory: basin_bmp_sim.science.annual.evaluator:create_evaluator
input_files:
  model_config: formulation.yaml
metrics:
  - name: TN_export
    unit: kg/yr
    spatial_support: outlet
    location_ids: [O1]
    temporal_support: annual
    paired_baseline: true
targets:
  - name: nitrogen_reduction
    metric: TN_export
    location: O1
    quantity: change
    operator: '<='
    threshold: -100
```

Declare `<pollutant>_export` for every configured pollutant, using its normalized
name, and include every configured outlet. Units and support must match the
adapter's independently declared `kg/yr`, `outlet`, `annual` and paired-baseline
semantics. The runner rejects mismatches without unit conversion. Here the
target specifies a reduction of at least 100 kg/year from the paired modeled
baseline. Choose thresholds appropriate to the analysis.

Reuse retained inventories to compare compatible formulations. Align metric
semantics, scientific experiment identifiers and forcing assumptions before
interpreting matched comparisons. The same evaluation seed alone cannot
establish equivalent physical forcing across different formulations.

### Scientific response, parameter sets and replicates

Each evaluator call creates a fresh scientific realization. Its baseline and
scenario share sampled load-generation state. The adapter samples configured
pathway efficiencies and failures, applies the supplied treatments to remaining
loads, and performs native mass accounting. It retains the inventory's physical
designs and cost, including unknown cost, without further placement, design or
economic draws.

Outlet export sums parcel areal load rates multiplied by parcel area and the
configured parcel-to-outlet delivery coefficients. Nutrient and sediment
coefficients can differ. The paired baseline is the modeled delivered load.
Observed outlet means remain separate scientific inputs. Scenario values use
final treated loads. `change` is scenario minus baseline, so reductions are
negative and increases remain signed. Overlapping outlets cannot be summed as
disjoint loads.

A parameter set fixes the scientific assumptions shared by its replicates.
For example, an outer draw of failure probability represents uncertainty about
that probability, while replicate-specific failure events represent conditional
BMP outcomes. The optional factory parameters support `bmp_fail_rate` and
`bmp_fail_reduction`, the multiplier on efficiencies when failure occurs. Other
scientific distributions belong in the formulation's input tables. The
following illustrative experiment varies failure probability across five
parameter sets and evaluates ten stochastic replicates within each.

```yaml
parameters:
  bmp_fail_reduction: 0.25
experiment:
  parameter_sets: 5
  replicates: 10
  parameter_draws:
    bmp_fail_rate:
      classification: epistemic
      distribution: uniform
      low: 0.05
      high: 0.25
  sources:
    - name: bmp_failure
      classification: aleatory
      scope: bmp
      description: Conditional failure events for the sampled probability
```

The outer draw overrides the formulation's failure probability and stays fixed
within its parameter set. Justify the bounds and uncertainty classifications
for the study. Fixed scientific distributions with no stochastic failures can
isolate physical inventory variability. The
[uncertainty guide](../uncertainty_analysis.md) explains the ensemble hierarchy
and the roles of inventories, formulations, parameter sets and replicates.

### Animal feeding operations and features

Fixed inventories support the bundled AFO concentration-increment method with
PLET/RUSLE and the mass-based method with either annual formulation. The
[AFO guide](animal_feeding_operations.md) specifies inputs and equations. Animal
counts, manure allocation and other uncertain scientific inputs are sampled
once for each baseline. Field and direct feedlot sources remain separate.
Ordinary field BMPs leave the direct feedlot source unaffected. Where mass-based
manure recovery is configured, a feedlot BMP can increase receiving-field
nutrient export, delivered using each receiving parcel's own outlet factors.
The practice code alone does not imply recovery.

If the formulation defines `feedlot_bmp_cps`, explicitly declare the same set of
integer codes in the evaluation parameters, even for inventories with no
feedlot placements.

```yaml
parameters:
  feedlot_practice_codes: [313]
```

These are fixed source-targeting semantics. They must match the formulation
and cannot be sampled as scientific uncertainty parameters. Omit the field or
use an empty list when the formulation has no feedlot codes. Cross-model
comparisons require agreement on this source targeting as well as the domain.
Configured feedlot codes must belong to the native infield practice family.

A physical `feature` design identifies a facility independently of its host.
Set `feature_id` to its scientific `afo_id`, `pid` to its host parcel and
`area_ha` to its modeled `feedlot_area_ha`. Supply `length_m` for length-based
costing. The generator uses facility dimensions for corresponding cost
components. The evaluator checks facility identity and area, retains the
supplied cost, and does not establish engineering validity of the length.

Feature designs contain no parcel-treatment fractions or treatment CSV rows.
Join placements to facility geometry by `feature_id` or hosts by `pid`.
Feature-specific annual evaluation requires exactly one configured AFO at the
selected host. A host with multiple operations is rejected for this design,
as is a non-feedlot feature. The broader core generator supports multiple
features on one parcel, subject to the selected evaluator's capabilities.

A full-host infield feedlot placement remains valid as a source marker with
project-level or unknown costs. It acts on the combined feedlot source if
multiple operations share the host. Its whole-parcel footprint is unsuitable
as a facility area for dimension-based costing. Receiving-field manure changes
are scientific consequences and add no physical installations to the inventory.

## Native sequential execution

The optional native command uses selection and execution settings in its
formulation YAML, including `n_scenarios`, `parallel`, `bmp_limit_n` and
`bmp_limit_usd`.

```bash
basin-bmp-sim formulation.yaml --outputs outputs/native_run --seed 42
```

It directly calls the native generator and annual realization. The YAML must
include the native selection and economic inputs required by this route.
`study.yaml` strategies and `evaluation.yaml` experiment definitions are
expanded by the primary study workflow, independently of this command.

Native selection uses configured weights, eligibility and stopping limits.
Weights do not adapt to preceding environmental responses. Count, cumulative
cost and exhaustion checks stop further placement. The budget check precedes
the next placement, so an applied BMP can take cumulative cost over the limit.

Native outputs include `run_manifest.json`, per-realization BMP and parcel
Parquet tables, metrics, trajectories, applicable load/AFO diagnostics and
`scenario_definitions/sN.json` replay files. The CLI renders summary plots after
the scientific run. See the [output reference](input_output_reference.md).

### Native operation order

The native coordinator shares one sequential random generator between physical
and scientific contexts. Preserving the order below preserves the historical
meaning of its seeded draws.

| Stage | Operation |
|---|---|
| Initialization | Validate domain, initialize baseline loads and AFO state, and check replay identity. |
| Selection | Select an eligible host and practice. |
| Scientific draws | Sample pathway efficiencies and failure state. |
| Design | Sample physical dimensions and treatment fractions. |
| Response | Apply the BMP to current loads and sample/apply relevant AFO recovery. |
| Cost | Sample cost and complete the placement replay record. |
| Accounting | Reconcile signed parcel mass changes, add cost to output and update delivered effects. |

Accounting makes no second cost draw. A placement failure prevents advancement
and publication of a completed replay. Restart with a fresh realization because
partly mutated scientific state is not rolled back. Domain checks include
ordered identities, geometry, selection alignment and probabilities, and
acyclic upstream connectivity. Publication checks finite state and effects.
Negative removal is retained when it represents a load increase.

### Native replay

Replay requires the original formulation, parameterization, scientific inputs,
base seed, realization count and stopping settings, with a fresh output path.

```bash
basin-bmp-sim formulation.yaml --outputs outputs/native_replay --seed 42 --scenario-replay-dir outputs/native_run/scenario_definitions
```

The runner loads every expected replay before launching workers. Loading and
realization startup validate ordered domain, identity, seed, formulation mode
and placement data. Missing records fail instead of silently generating
replacements. Replays reuse
recorded selection, design, efficiency, failure, recovery and cost values.
Baseline scientific state is initialized again from the original inputs and
worker seed. Saving or collecting replay records makes no random draws.

`AnnualReplayRecord` and `PlacementReplayRecord` in `outputs.annual_replay`
retain version-1 JSON fields, including `scenario_id`. The pending scientific
request `science.bmp_response.records.BMPResponseInputs` has no cost and is
separate from these completed records. Physical inventories omit scientific
response draws, allowing evaluation under new assumptions. Replay compatibility
is limited to its original scientific inputs and seed policy.

## Randomness and parallel execution

### Independent evaluation streams

The annual adapter records `annual-named-science-v1` as `evaluator_rng_policy`.
It draws a root from the evaluation RNG and derives named streams for
parameter/group draws, hydrology, surface and groundwater concentrations,
statistical loads, animal populations and days, excretion, manure allocation,
management, export and AFO hydrology. Shared `sample_group` and inherited
hydrology semantics remain active. Animal rows sharing an operation and species
are distinguished by within-group row order, which must remain stable for
matched experiments.

BMP efficiency draws are keyed by host PID, CPS, parcel/feature identity and
pollutant. Failure and per-placement recovery use separate streams. Given the
same root and unchanged identities, additional BMPs or a different placement
order do not reassign other placements' response draws. Final responses still
depend on treatment order through interactions, depletion and recovery. Named
streams also retain any dependence introduced by shared groups or equations.

Matching roots requires the same realization, parameter-set and replicate
identifiers and evaluation seed policy. The independent framework separates
physical/economic seeds from scientific evaluation seeds. Standalone inventory
evaluation is serial, while streaming studies use spawned workers and committed
batches. Changing worker count preserves study identity and seeds. Consult
[study execution](../study_execution.md) for scheduling and resume.

### Native seed policy

The native runner derives 32-bit child-state seeds through `SeedSequence` and
uses the sequential worker stream described above. Its `joblib` configuration
controls realization-level parallelism.

```yaml
random_seed: 12345
parallel:
  n_jobs: -1
  max_nbytes: "1M"
  temp_folder: "/tmp/bmp-loky"
```

Choose a valid temporary directory for the platform. Archive code, scientific
inputs, seed and runtime versions and verify reproducibility in that environment.
Equal root seeds across native and independent routes do not imply equal
physical inventories or scientific draws. Use fixed scientific inputs when
checking equation-level equivalence between the routes.

## Architecture and scientific state

Both routes share prepared full-domain inputs and response equations. These
are the main source boundaries, relative to `src/basin_bmp_sim/`.

| Source | Responsibility |
|---|---|
| `config/annual/` | YAML, scientific and optional native strategy inputs, validation, coverage, spatial preparation and asset discovery. |
| `science/annual/inputs.py` | `PreparedAnnualInputs`, including routing, upstream indices and scientific lookups. |
| `science/annual/context.py`, `state.py`, `realization.py` | Per-realization context, pathway/AFO state, baseline, sequential responses, accounting and delivery. |
| `science/annual/evaluator.py` | Fixed-inventory interpretation, metrics and optional reconciled per-BMP attribution. |
| `science/formulations/` and `science/bmp_response/` | Supported formulation/process registries, equation binding, baseline implementations and practice responses. |
| `science/hydrology/`, `sediment/`, `afo/`, `routing/`, `accounting/` | Hydrology, sediment, manure dynamics, outlet delivery and scientific accounting. |
| `bmp_generation/` and `execution/annual/` | Reusable physical algorithms, prepared native placement inputs, coordinator and native ensemble scheduling. |
| `outputs/native_annual.py`, `annual_replay.py`, `annual_trajectories.py` | Native publication, completed replay and trajectory records. |

Prepared records have frozen fields, and workers treat their nested tables and
lookups as read-only. Each realization owns sampled arrays, AFO ledgers and
placement cursors. Native eligible hosts map into the full scientific parcel
domain. Selection row order contributes to the meaning of seeded native draws.

BMPs update one `AnnualResponseState` sequentially. PLET/RUSLE diagnostics
reference its current pathway array and keep a separate baseline snapshot.
Groundwater belongs to the subsurface pathway. Recovery can affect receiving
parcels beyond the placement host. Registries enforce supported process and
response combinations. Adding an arbitrary equation combination still requires
scientific assessment and suitable inputs. External models use the general
[whole-inventory evaluator contract](../model_integration.md).

## Output integrity and provenance

Native execution requires a new or empty output directory. The CLI checks it
before opening its log. The runner reserves `run_manifest.json`, allowing only
an already created driver `log.txt`. Failed execution leaves an incomplete
manifest. Completion records the scientific file inventory after collecting
all realizations and trajectories, excluding the manifest and later CLI plots.
Native execution has no checkpoint resume or overwrite mode. Use a fresh path
for each run or replay and avoid concurrent writers.

Output paths cannot overlap declared scientific inputs, including protected
SQLite/GeoPackage companion names. Checkpoint and close database writers before
reading their files. A nonempty `-wal` or `-journal` may hold committed data
absent from the main database. Readers use read-only connections and close them
explicitly. Preserve these companions when resolving an integrity error.

Primary streaming studies additionally fingerprint configuration, declared and
discovered assets, discoverable evaluator source, installed framework source
and data, selected runtime versions and committed artifacts. Resume verifies
identity and committed batches. A detected input change invalidates the run
even if the original file is restored. Fingerprints cannot comprehensively
capture undeclared files, remote state, native-library contents or changes
restored between checks. Declare external assets and retain an environment
specification. See [study execution](../study_execution.md) for run ownership.

Safe YAML loading rejects duplicate keys, including merged duplicates. Native
case-insensitive normalization rejects equivalent spellings in its namespaces.
Scientific identifiers follow their own case-sensitive contracts. Shared JSON
publication uses unique same-directory temporary files and bounded retries for
transient Windows replacement failures. Each file is published separately.

## Scientific validation and interpretation

A normal native run validates configurations, distributions, GeoPackages,
foreign keys, physical domains and coverage before simulation. There is no
`--validate-only` option. Coverage follows parcel > HUC > domain > parcel-default
inheritance. A domain-derived metric analysis CRS is used for parcel/outlet
geometry and physical quantities.

Software tests check scientific execution, signed mass reconciliation, serial
stacking, replay, delivery factors, nested/independent outlets and publication.
Their scope is implementation consistency. Scientific validation must assess
the assumptions used for the particular watershed.

For the statistical formulation, justify parcel load rates, pathways and BMP
response distributions from monitoring, other model results or documented
elicitation. Compare implied baselines against observed or independent loads.
For PLET/RUSLE, compare reference calculations, runoff, infiltration, sediment,
concentrations, nutrient export and mass balance. Justify supplied land-cover/HSG
hydrology tables and their Curve Number/infiltration distributions.

The annual assumptions include multiplicative pathway efficiencies on remaining
loads, serial BMP stacking, user-specified net BMP effects and delivery-factor
routing. Statistical pathways have only their declared meaning. PLET/RUSLE
supports surface and subsurface pathways, with groundwater concentration and
lookup-derived infiltration determining subsurface loads. Delivery accounting
uses parcel reductions and their respective outlet coefficients. Validation of
that convention also requires checking actual drainage and outlet membership.

The adapter returns annual outlet exports and optional per-BMP attribution.
Detailed parcel, pathway, AFO and trajectory diagnostics belong to native output.
Attributed prefix changes need careful interpretation because they need not
represent independent simulations of each partial inventory. See
[ensemble analysis](../ensemble_analysis.md).

Outcome distributions are conditional on the included equations, distributions,
physical inventories, routing and uncertainty design. Sampling does not quantify
omitted processes automatically. Report the formulation, source version, input
sources, pathway and failure assumptions, parameter sets, replicate counts,
seeds, delivery/cost conventions, validation evidence and remaining limits.

## Historical workflow migration

The selected-backend producer, BMI adapters, startup manifests and array
exchanges have been retired. New model integrations supply
`evaluator(inventory, rng)` through a factory with declared metrics and any
required resource cleanup. The former CLI sidecar/backend options report
migration errors. See [development](../development.md) for source migration.

Completed annual result-v2 JSON files remain readable through
`outputs.annual_ensemble` and the [historical analysis tools](ensemble_analysis.md).
The Python helper
`outputs.annual_ensemble.export_ensemble_replays(result_file, output_dir)`
extracts saved version-1 replays without overwriting existing files. It has no
CLI. Historical selected ensembles used a 64-bit child-seed schedule and may
have different providers and identities. Exporting replays does not convert
them to the native 32-bit schedule.

Partial selected-backend checkpoints cannot resume as studies. Source changes
also change current workflow provenance. Finish partial work in its original
environment or start a fresh directory. Preserve original identities for
completed-result analysis and regenerate current software verification evidence
as described in [development](../development.md).
