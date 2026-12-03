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
| Saved record of a coupled run / coupled replay record | Recorded physical choices and placement-specific scientific draws used to reproduce an annual coupled run with its original inputs and seeds. It is distinct from a physical inventory. |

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

## What is a coupled replay record?

In a **coupled run**, BMP selection and scientific evaluation proceed together, one implementation at a time. This execution path can support strategies that use scientific feedback before the next selection. A **saved record of a coupled run** retains the realized placement choices, designs, efficiencies, failures, costs and recovery information needed by that path. The Python name is `CoupledReplayRecord`.

**Replay** means reproducing that run using its recorded choices and placement-specific scientific draws, together with the original scientific inputs, configuration and seeds. The record is not a complete snapshot of scientific state: for example, baseline load sampling still depends on the original inputs and seed. `Replay` is the intended term; `relay` would mean passing information onward.

A physical inventory serves a different purpose: it describes what was implemented so that the same implementations can be evaluated under different scientific formulations or assumptions. It excludes efficiencies, failures and other model-dependent response draws. No new user configuration file is required by the internal replay-class rename.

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
| `implementation` | Physical strategy preparation, eligibility, placement, design and costs; explicitly named coupled generation and replay modules. |
| `domain` | Physical inventory and landscape contracts, identifiers, statistics and cost-table validation. |
| `science.formulations` | Supported formulation definitions, method-plan construction, and annual scientific assembly. |
| `science.annual.evaluator` | Bundled annual interpretation of physical inventories and extraction of declared scientific results. |
| Other `science` packages and `bmp` | Scientific process calculations, practice definitions and response methods reused by formulations. |
| `contracts.evaluation` | Public evaluator protocol, metric declarations and pure result/attribution validation. |
| `execution.evaluation` | Shared evaluator preparation, resource lifetime, seeded invocation and result assembly. |
| `interfaces` | Forwarding evaluator imports and the older annual BMI contracts/adapters during migration. |
| Other `execution` modules | Study commands, run orchestration, CLI argument handling, provenance and checkpoint management. |
| `analysis` | Numerical summaries, uncertainty decomposition, target attainment and strategy comparisons. |
| `analysis.reporting` | All figure rendering and plot indexes for completed results. |
| `analysis.annual.bmp_summaries` | Numerical BMP summaries for the native annual output contract. |
| `outputs.annual_trajectories` | Validation, collection, reading and writing of persisted annual trajectory records. |
| `config` | Bundled annual input loading, normalization and validation. |
| `verification` | Software contract, portability and release-evidence checks. These checks establish tested software behavior; scientific validity requires separate evidence. |

## Python import changes and compatibility

Use the canonical paths below in custom scripts. The former top-level
`reporting` and `certification` packages have been removed; their imports and
module commands must be updated. Evaluator imports retain their explicit
forwarding modules during the current contract migration.

| Previous internal name | Canonical name |
|---|---|
| `scenarios.standalone.StandaloneStrategy` | `implementation.strategy.ImplementationStrategy` |
| `scenarios.generator.StochasticScenarioGenerator` | `implementation.coupled_generator.CoupledImplementationGenerator` |
| `scenarios.generator.BMPScenario` | `implementation.coupled_replay.CoupledReplayRecord` |
| `scenarios.generator.RealizedBMPPlacement` | `implementation.coupled_replay.CoupledPlacementRecord` |
| `scenarios.generator_context.GeneratorModelContext` | `implementation.coupled_context.CoupledImplementationContext` |
| Other `scenarios.*` modules | Corresponding `implementation.*` modules |
| `science.assemblies.annual_model_realization` | `science.formulations.annual_realization` |
| `science.assemblies.statistical_annual` | `science.formulations.statistical` |
| `science.assemblies.plet_rusle_annual` | `science.formulations.plet_rusle` |
| `science.formulations.formulation_registry` | `science.formulations.registry` |
| `science.formulations.formulation_builder` | `science.formulations.builder` |
| `results.plotting` or `reporting.annual_figures` | `analysis.reporting.annual_trajectory_figures` |
| `reporting.inventory_figures` | `analysis.reporting.inventory_figures` |
| `reporting.comparison_figures` | `analysis.reporting.annual_comparison_figures` |
| `reporting.uncertainty_figures` | `analysis.reporting.annual_uncertainty_figures` |
| `reporting.bmp_summary` | `analysis.annual.bmp_summaries` |
| `reporting.trajectory_loading` and `reporting.trajectory_output_manager` | `outputs.annual_trajectories` |
| `certification.acceptance`, `.portability`, `.release_evidence` and `.release_gate` | Corresponding `verification` modules |
| `certification.local_certification.run_local_certification` | `verification.local_verification.run_local_verification` |
| `certification.portability.certify_portability` | `verification.portability.verify_portability` |
| `interfaces.inventory_evaluation.MetricSpec` and metric/result validation | `contracts.evaluation`; forwarding imports remain available |
| `interfaces.inventory_evaluation.evaluate_inventory` and `evaluation_seed` | `execution.evaluation`; forwarding imports remain available |
| `interfaces.annual_inventory_evaluator.create_evaluator` | `science.annual.evaluator.create_evaluator`; the old factory forwards and retains nested asset discovery |

Independent figure rendering is owned by
`analysis.reporting.inventory_figures.plot_report`; `execution.plot_inventory`
retains CLI handling. The annual trajectory, comparison and uncertainty
renderers share the same `analysis.reporting` directory. Numerical BMP
summaries live in `analysis.annual.bmp_summaries`, and persisted annual
trajectory I/O lives in `outputs.annual_trajectories`.

The primary commands remain `basin-bmp-run` and `basin-bmp-report`. The project display name is **Basin BMP Simulation Framework**; the distribution remains `basin-bmp-sim` and Python imports remain rooted at `basin_bmp_sim`. A repository hosting rename is separate from source-package organization.

Versioned data contracts retain their established field names, including
`scenario` in independent responses, `scenario_id` in coupled replay and native
`n_scenarios` settings. The older BMI execution path and its public schema are
still present in this release; they are scheduled for replacement rather than
being requirements of the new evaluator contract. Reporting now resides under
`analysis/reporting`, and software checks use `verification`. The broader
`bmp_generation` and scientific-source reorganization, along with BMI removal,
remain subsequent work.

Acceptance, portability and release-gate reports now use schema version 4;
acceptance and portability use explicit verification scope names. Their
current checks still describe the annual BMI route. Regenerate older release
evidence for the current source; changing a
schema number or recorded hash does not make old evidence current. This is
separate from reading completed scientific results, whose output schemas and
filenames are unchanged. See [annual release verification](bundled_models/release_verification.md).

Framework source paths and contents are part of execution provenance. A source reorganization therefore changes run fingerprints even when scientific calculations are equivalent. Finish a partial run with its original code and environment, or start a fresh output directory after updating; do not edit recorded hashes to force checkpoint reuse. Compatible completed outputs can be reported through the normal manifest-verification path without re-executing their scientific evaluations. Preserve their original provenance. See [run integrity](run_integrity.md) and [study reporting](study_execution.md#reporting).
