# Terminology and source organization

[Documentation index](index.md) | [Concepts and experimental design](concepts.md) | [Framework architecture](framework_architecture.md)

## Scientific and workflow terms

| Term | Meaning in this framework |
|---|---|
| Study | A configured comparison of implementation strategies using a shared scientific evaluation definition, execution settings and decision-analysis settings. |
| Implementation strategy | Rules and assumptions for the physical implementations: sites, practice eligibility, selection weights, designs, optional costs and stopping constraints. |
| Physical BMP inventory / inventory realization | One ordered collection of realized implementations. It carries physical designs, host and optional feature IDs, treatment fractions and optional costs. |
| Model | A broad scientific representation used to explain or predict a system. The word can also refer to its software implementation or a configured application. |
| Model structure | The represented scientific processes, states, pathways, spatial units and relationships. In broader usage this also includes their mathematical forms. |
| Model formulation | The selected equations, process representations and assumptions that specify how predictions are calculated. It embodies the structural choices. |
| Parameterization | The assigned scientific parameter values, distributions, dependencies and spatial assignments used with a formulation. It may be fixed or stochastic. |
| Parameter set | One set of scientific parameter values. In a controlled experiment, the outer sampled values are shared across every selected inventory and its repetitions. |
| Parameter realization | One particular draw from a stochastic parameterization. |
| Scientific evaluator | The callable interface that evaluates a physical inventory and returns declared numerical responses, using its chosen scientific implementation. |
| Scientific evaluation / scientific realization | One execution for one physical inventory under a selected parameter set and specified or sampled scientific conditions. |
| Ensemble | A collection of inventory realizations or scientific evaluations. State which is counted: scientific repetitions do not create additional physical inventories. |
| Baseline | The scientific reference condition used for a paired comparison. Its assumptions, forcing and spatial and temporal support must be defined by the evaluator. |
| Scenario | A general hypothetical management or environmental condition; also the retained schema name for the evaluated condition. It is not the canonical name for every strategy, inventory or evaluation. |
| Annual replay record | Completed physical choices and placement-specific scientific draws used to reproduce a native annual realization with its original inputs and seeds. It is distinct from a physical inventory. |

A **model** remains a useful general term. Use **model formulation** when
identifying its scientific representation and **parameterization** for its
parameter specification. Forcing, observed domain attributes, initial
conditions, physical inventories and execution settings are separate input
roles; they are not all scientific parameters.

A scientific evaluator may report individual attributable BMP impacts as well as aggregate impacts. An **attributed trajectory** cumulatively sums those individual contributions in the declared ordering. Its intermediate points are not automatically independent simulations of partially implemented inventories. See [graphical reporting](graphical_reporting.md).

## Structure, formulation and parameterization

These terms are a project convention, not four universally agreed levels of a
hierarchy. Structure and formulation overlap: choosing different process
equations is commonly treated as a structural alternative in hydrology.
Scientific model structure is also distinct from source-code organization.
Moving Python files without changing scientific behavior does not change the
scientific model structure.

For a simplified fractional-removal relationship,
`L_out = L_in * (1 - efficiency)`, the equation is part of the formulation.
Assigning `efficiency = 0.4` is a fixed parameterization; assigning a distribution
and a documented sampling scope is a stochastic parameterization. Adding
nutrient storage and later release changes the represented structure and
requires an expanded formulation.

The project uses **parameterization** for parameter specification. Some
Earth-system modeling communities also use that word for an approximate
process scheme. Use **process formulation** or **process representation** for
that meaning here. This distinction is useful but does not claim that all
other frameworks use identical definitions. For example, [SUMMA's configuration
guide](https://summa.readthedocs.io/en/latest/configuration/SUMMA_configuration/)
uses parameterization for process alternatives and distinguishes parameter
values separately.

The canonical examples represent **two model formulations, each with
deterministic and stochastic parameterizations**. A statistical formulation
can use fixed values, and a process-based formulation can use sampled uncertain
parameters. Fixed scientific parameters do not make physical BMP placement
deterministic. Introducing a new stochastic process in the governing equations
can itself change the formulation.

| Change | Description |
|---|---|
| Change a removal coefficient within the same equation | Parameter change |
| Change its distribution, sampling scope or correlation assumptions | Parameterization change |
| Replace a removal fraction with a contact-time relationship | Formulation change; also a structural alternative under broader usage |
| Add a previously omitted transport or storage pathway | Structure and formulation change |
| Move a BMP to another parcel | Physical inventory/scenario change |
| Use another precipitation record | Forcing-data change |
| Change worker count or number of repetitions | Execution/experiment change |
| Move source modules or replace an interface while preserving calculations | Software organization or execution change |

A scientific option is not an ordinary numerical parameter just because it is
written in YAML. The formulation identifier, selected scientific process
options and software version together identify the scientific setup. See
[model integration](model_integration.md) for the evaluator contract.

## What is an annual replay record?

The native annual workflow selects and evaluates BMPs sequentially. A completed
**annual replay record** retains the realized choices, designs, efficiencies,
failures, costs and AFO recovery draws. Its Python types are
`outputs.annual_replay.AnnualReplayRecord` and `PlacementReplayRecord`.

**Replay** means reproducing that realization using its saved choices and
placement-specific draws, together with the original scientific inputs,
configuration and seed. It does not mean forwarding data to another component,
and it is not a complete snapshot of scientific state. Baseline load sampling
still depends on the original inputs and seed.

The runtime scientific request is a separate `BMPResponseInputs` value in
`science.bmp_response.records`. It supplies a physical choice and design plus
scientific response inputs. It has no economic cost and is not a completed
replay record. Scientific accounting can finish without a cost; the native
coordinator adds the sampled cost to its native output record.

A **physical inventory** describes what was implemented so it can be evaluated
under different formulations or parameterizations. It excludes efficiencies,
failures and recovery draws. A completed annual replay includes those values
because its purpose is reproducing one scientific realization. No additional
YAML file is required by this internal distinction.

The older name `CoupledReplayRecord` has been retired. The saved version-1 JSON
fields, including `scenario_id`, remain unchanged. See [annual execution and
replay](bundled_models/annual_execution.md).

## Configuration roles

| File or block | Main question it answers |
|---|---|
| `study.yaml` | Which implementation alternatives should run, how should they execute, and which decision analyses should be reported? |
| `strategy_defaults`, inline strategy entries, or separate strategy YAMLs | How are physical inventories generated? |
| `evaluation.yaml` | Which scientific evaluator, experiment, response metrics and targets apply to those inventories? |
| `formulation.yaml` | How is a bundled model formulation parameterized, and where are its scientific inputs? |
| `bmp_cost.csv` | Which fixed or stochastic component costs apply to the implementations? |

File names express their roles; the framework does not require all external evaluators to use these exact files. In the bundled annual adapter, the existing key `input_files.model_config` points to `formulation.yaml`. Scientific dependencies referenced from that file are discovered and fingerprinted by the file runners; external evaluators declare their assets explicitly.

One study has one shared evaluation definition. Structural comparisons use separate scientific evaluations of retained inventories or separate studies. Identical inventories fix the physical input, but compatible metrics, matched environmental forcing and scientific comparability still need deliberate experimental design. See [study execution](study_execution.md) and [uncertainty experiments](uncertainty_experiments.md).

## Source ownership

| Package or module under `basin_bmp_sim` | What belongs there |
|---|---|
| `bmp_generation` | Physical strategies, placement eligibility and selection, designs, and costs. |
| `domain` | Inventory and landscape contracts, physical placement values, identifiers, and numeric validation. |
| `config` | Configuration parsing, asset resolution, and file loading/validation; includes strategy and experiment preparation. |
| `contracts.evaluation` | Public whole-inventory evaluator protocol, metric declarations and pure result/attribution validation. |
| `execution.evaluation` | Evaluator preparation, seeded invocation, validation and optional resource cleanup. |
| `execution.annual` | The native annual runner and direct coordination of placement, scientific response and cost. |
| Other `execution` modules | Study and lower-level commands, orchestration, experiments and run lifecycle. |
| `science.formulations` | Supported formulation definitions, registry and method-plan construction. |
| `science.annual` | Bundled annual input preparation, scientific state/realization, and fixed-inventory evaluator. |
| `science.bmp_response` | Scientific efficiency/failure sampling and `BMPResponseInputs`. |
| Other `science` packages and `bmp` | Scientific process calculations, practice definitions and response methods reused by formulations. |
| `analysis` | Numerical summaries, uncertainty decomposition, target attainment and strategy comparisons. |
| `analysis.annual` | Numerical analysis of native or previously completed annual results. |
| `analysis.reporting` | All figure rendering and plot indexes. |
| `outputs` | Persisted inventory/evaluation/streaming readers, annual replay and annual result/trajectory formats. |
| `common` | Shared numerical sampling, seed helpers, provenance, path safety and basic I/O. |
| `verification` | Software contract, portability and release-evidence checks; empirical scientific validity needs separate evidence. |

The `implementation` and `interfaces` source directories have been removed.
General model integrations use the callable evaluator contract. The native
annual workflow uses ordinary Python calls and does not require BMI methods,
exchange arrays, logical clocks or RNG-state transport.

The scientific source is still partly contextual: prepared mappings include
fields needed by native placement, and scientific kernels maintain some mutable
pathway and AFO state on `AnnualScientificContext`. The annual coordinator is an
internal implementation for the bundled formulations. It is not a universal
scientific interface or a promise that arbitrary models share its internal
state. See [framework architecture](framework_architecture.md).

## Python import changes and compatibility

Custom scripts must use the canonical owners. The retired modules are not
forwarding stubs. All paths in the table are relative to `basin_bmp_sim`.

| Previous internal name | Canonical owner |
|---|---|
| `implementation.strategy.ImplementationStrategy` | `bmp_generation.strategy.BMPStrategy` |
| `implementation.strategy_inputs`, `implementation.parcel_source` | `config.strategy`, `config.parcel_source` |
| `implementation.bmp_designs`, `placement_selection`, `eligibility`, `costs` | Corresponding `bmp_generation.designs`, `selection`, `eligibility`, `costs` modules |
| `implementation.sampling` | `common.sampling` |
| `bmp.sampling.efficiency` and scientific draws formerly in `implementation.coupled_generator` | `science.bmp_response.sampling` |
| `implementation.coupled_generator.CoupledImplementationGenerator` | `execution.annual.generation.AnnualPlacementGenerator` |
| `implementation.coupled_context.CoupledImplementationContext` | `execution.annual.context.AnnualPlacementContext` |
| `implementation.coupled_replay.CoupledReplayRecord` | `outputs.annual_replay.AnnualReplayRecord` |
| `implementation.coupled_replay.CoupledPlacementRecord` | `outputs.annual_replay.PlacementReplayRecord` for completed records; `science.bmp_response.records.BMPResponseInputs` for scientific requests |
| `science.model_context.ScenarioModelContext` | `science.annual.context.AnnualScientificContext` |
| `science.prepared_inputs.PreparedModelInputs` | `science.annual.inputs.PreparedAnnualInputs` |
| `science.formulations.annual_realization` | `science.annual.realization` |
| `interfaces.inventory_evaluation` | `contracts.evaluation` for declarations/validation; `execution.evaluation` for invocation/lifecycle |
| `interfaces.annual_inventory_evaluator:create_evaluator` | `science.annual.evaluator:create_evaluator` |
| `interfaces.uncertainty` | `config.experiments`, `execution.experiments` and `common.random_streams`, according to responsibility |
| `execution.input_provenance` | `common.provenance`, `config.evaluation` and `config.annual.assets`, according to responsibility |
| `execution.monte_carlo_driver.Model` | `execution.annual.runner.AnnualEnsembleRunner` |
| Top-level `reporting` modules | `analysis.reporting` renderers, `analysis.annual.bmp_summaries` numerical summaries and `outputs.annual_trajectories` persistence |
| Top-level `certification` modules | `verification` modules and verification-named functions |

Update an old annual evaluator factory in `evaluation.yaml` to
`basin_bmp_sim.science.annual.evaluator:create_evaluator`. This canonical path
retains nested scientific asset discovery. Independent evaluators keep the
factory/callable contract described in [model integration](model_integration.md).

Scripts using the former constants module can find unit specifications, field
names and scientific parameters in the [constants import mapping](source_migration.md#imports-from-the-former-constants-module).

The primary commands remain `basin-bmp-run` and `basin-bmp-report`.
`basin-bmp-sim` remains the optional native annual command; the former
selected-backend options and external annual BMI protocol are retired.
[Annual execution](bundled_models/annual_execution.md) explains that migration.
Previously completed annual result JSON can still be read by the retained
annual analysis tools; old execution checkpoints are not a new execution API.

The project display name is **Basin BMP Simulation Framework**; the distribution
remains `basin-bmp-sim` and Python imports remain rooted at `basin_bmp_sim`.
Repository hosting names are unchanged. Versioned data contracts retain
`scenario` in independent responses, `scenario_id` in annual replay, native
`n_scenarios` settings and established native output filenames.

Source paths and contents are part of execution provenance. A reorganization
therefore changes run fingerprints even when calculations are equivalent.
Finish a partial run with its original code/environment, or start a fresh
output directory after updating; do not edit recorded hashes to force reuse.
Compatible completed outputs can be reported through manifest verification
while retaining their original provenance. Regenerate software verification
evidence for the current source and execution route. See [run
integrity](run_integrity.md), [study reporting](study_execution.md#reporting) and
[release verification](bundled_models/release_verification.md).
