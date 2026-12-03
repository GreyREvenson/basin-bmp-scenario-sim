# Terminology and source organization

[Documentation index](index.md) | [Concepts and experimental design](concepts.md) | [Framework architecture](framework_architecture.md)

## Scientific and workflow terms

| Term | Meaning in this framework |
|---|---|
| Study | A configured comparison of implementation strategies using a shared scientific evaluation definition, execution settings and decision-analysis settings. |
| Implementation strategy | Rules and assumptions for the physical implementations: sites, practice eligibility, selection weights, designs, optional costs and stopping constraints. |
| Physical BMP inventory / inventory realization | One ordered collection of realized implementations. It carries physical designs, host and optional feature IDs, treatment fractions and optional costs. |
| Model formulation | A mathematical representation of environmental processes and their relationships. The bundled annual formulations use statistical load generation or PLET/RUSLE. |
| Parameterization | The coefficients, distributions, data and other scientific settings supplied to a model formulation. It may be deterministic or stochastic. |
| Parameter set | One set of scientific parameter values. In a controlled experiment, the outer sampled values are shared across every selected inventory and its repetitions. |
| Scientific evaluator | The callable interface that evaluates a physical inventory and returns declared numerical responses, using its chosen scientific implementation. |
| Scientific evaluation / scientific realization | One execution for one physical inventory under a selected parameter set and specified or sampled scientific conditions. |
| Ensemble | A collection of inventory realizations or scientific evaluations. State which is counted: scientific repetitions do not create additional physical inventories. |
| Baseline | The scientific reference condition used for a paired comparison. Its assumptions, forcing and spatial and temporal support must be defined by the evaluator. |
| Scenario | A general hypothetical management or environmental condition; also the retained schema name for the evaluated condition. It is not the canonical name for every strategy, inventory or evaluation. |
| Saved record of a coupled run / coupled replay record | Recorded physical choices and placement-specific scientific draws used to reproduce an annual coupled run with its original inputs and seeds. It is distinct from a physical inventory. |

A **model** remains a useful general term for a scientific implementation or external program. Use **model formulation** when referring specifically to its scientific representation, and **parameterization** when referring to the values, distributions and datasets supplied to it. A deterministic scientific parameterization does not make physical BMP placement deterministic.

A scientific evaluator may report individual attributable BMP impacts as well as aggregate impacts. An **attributed trajectory** cumulatively sums those individual contributions in the declared ordering. Its intermediate points are not automatically independent simulations of partially implemented inventories. See [graphical reporting](graphical_reporting.md).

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
| `science.formulations` | Formulation definitions, approved method-plan construction, and annual scientific assembly. |
| Other `science` packages and `bmp` | Scientific process calculations, practice definitions and response methods reused by formulations. |
| `interfaces` | Scientific evaluator and versioned BMI exchange contracts and adapters. |
| `execution` | Study commands, run orchestration, CLI argument handling, provenance and checkpoint management. |
| `analysis` | Numerical summaries, uncertainty decomposition, target attainment and strategy comparisons. |
| `reporting` | Figure rendering and output collection for completed results. |
| `config` | Bundled annual input loading, normalization and validation. |
| `certification` | Software contract, portability and release-evidence checks. This package name does not imply empirical validation or external certification of a scientific model. |

## Python import changes and compatibility

The terminology cleanup changes internal Python ownership without legacy alias modules. Update custom scripts that import the former internal paths:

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
| `results.plotting` | `reporting.annual_figures` |
| Other `results.*` modules | Corresponding `reporting.*` modules |

Independent figure rendering is owned by `reporting.inventory_figures.plot_report`; `execution.plot_inventory` retains CLI handling. Coupled comparison and uncertainty graphics live in `reporting.comparison_figures` and `reporting.uncertainty_figures`. Numerical analysis APIs remain in `analysis`.

The primary commands remain `basin-bmp-run` and `basin-bmp-report`. The project display name is **Basin BMP Simulation Framework**; the distribution remains `basin-bmp-sim` and Python imports remain rooted at `basin_bmp_sim`. A repository hosting rename is separate from source-package organization.

Versioned data contracts retain their established field names, including `scenario` in independent responses, `scenario_id` in coupled replay, native `n_scenarios` settings and BMI `scenario__*` variables. BMI factory module paths and the public exchange schema remain intact. These names have defined compatibility roles and are not interchangeable with the new internal class names.

Framework source paths and contents are part of execution provenance. A source reorganization therefore changes run fingerprints even when scientific calculations are equivalent. Finish a partial run with its original code and environment, or start a fresh output directory after updating; do not edit recorded hashes to force checkpoint reuse. Compatible completed outputs can be reported through the normal manifest-verification path without re-executing their scientific evaluations. Preserve their original provenance. See [run integrity](run_integrity.md) and [study reporting](study_execution.md#reporting).
