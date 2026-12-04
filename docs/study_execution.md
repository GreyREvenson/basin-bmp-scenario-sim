# Execute and report a complete study

The model-independent study interface runs all implementation strategies sharing a scientific evaluation definition. Use two commands from the repository root or another working directory:

```bash
basin-bmp-run study.yaml outputs/study
basin-bmp-report outputs/study
```

Install `.[reporting]` to produce figures, or `.[native]` for the bundled annual water-quality models and reporting. With an editable installation, reinstall after adding new command-line entry points. Without reinstalling, use `python -m basin_bmp_sim.execution.study run ...` and `python -m basin_bmp_sim.execution.study report ...`.

## Study configuration

```yaml
schema_version: 1
workflow: streaming
evaluation: evaluation.yaml
strategies:
  - name: strategy_A
    strategy: strategies/a.yaml
  - name: strategy_B
    strategy: strategies/b.yaml
streaming:
  retention: summary
  workers: 4
  batch_size: 8
  quantile_sample_size: 1000
analysis:
  budget_usd: 20000
  cost_effectiveness:
    metric: TN_export
    location: '1'
    quantity: change
    direction: decrease
  objectives:
    - metric: TN_export
      location: '1'
      quantity: scenario
      direction: decrease
  scientific_comparability_confirmed: true
```

Strategy and evaluation paths are relative to the study YAML. Each strategy and evaluation retains its own relative asset paths. Strategy names are unique portable folder names (letters, numbers, underscores and hyphens; no path separators or case-insensitive duplicates). The scientific evaluation YAML defines the shared experiment, metrics, targets and optional attributed response grids. Targets are automatically carried into the generated analysis configuration; do not repeat them in the study. Budget, cost-effectiveness and objectives are defined once in `analysis`. Confirmation of scientific comparability is required for Pareto comparisons; the orchestrator does not establish scientific comparability automatically.

### Inline strategies

For simple comparisons, define the common physical strategy once in `strategy_defaults` and give each alternative a name and its differing fields. The larger East Fork study uses this form:

```yaml
schema_version: 1
workflow: streaming
evaluation: evaluation.yaml
strategy_defaults:
  schema_version: 1
  base_seed: 42
  n_realizations: 100
  cost_table: bmp_cost.csv
  parcel_source:
    path: parcels.gpkg
    domain_path: domain.gpkg
    downstream_table: parcel_down
    weight_table: input_selection_weight
    default_eligible_cps: selected_practices
strategies:
  - name: mixed_100
    max_placements: 100
    practices: [340, 329, 590]
  - name: mixed_300
    max_placements: 300
    practices: [340, 329, 590]
  - name: cover_300
    max_placements: 300
    practices: [340]
```

Inline fields replace entire corresponding default fields (no recursive merge). Integer practice codes mean relative weight 1; supply ordinary practice mappings for other weights or design families. `default_eligible_cps: selected_practices` is an explicit uniform eligibility assumption for inline strategies, not a field-verified eligibility model. Use actual eligibility for substantive applications. Relative paths in inline strategies resolve against the study YAML. A file-backed entry uses only `name` and `strategy` and does not inherit defaults; either form can be used in a study. The runner saves expanded inline configurations in `strategy_configs/` with absolute input paths and verifies their contents on resume and reporting. See [physical strategies and cost tables](standalone_generation.md).

### Configuration roles and terminology

- `study.yaml`: alternatives, implementation defaults, execution and decision-analysis settings.
- `evaluation.yaml`: scientific evaluator, uncertainty experiment, response metrics and targets.
- `formulation.yaml`: the bundled scientific model formulation and its parameterization. `input_files.model_config` references this file; its scientific dependencies are discovered automatically.
- Optional strategy YAMLs: reusable physical implementation definitions.

A **model formulation** is a particular representation of environmental processes (for example statistical load generation or PLET/RUSLE). A **parameterization** specifies its coefficients, distributions and data. A scientific evaluation is one execution of that formulation and parameterization for a physical inventory and sampled conditions. The framework does not require every evaluator to use a formulation YAML; external evaluators have their own input contracts. This terminology distinguishes structural uncertainty from parameter uncertainty without changing the existing model-independent APIs. See the [terminology reference](terminology.md) for inventories, parameter sets, scientific realizations and coupled replay records.

Each study uses one `evaluation.yaml` shared across its strategies. To investigate alternative model formulations, use separate scientific evaluations of the same retained inventories or separate study configurations. A list of model formulations is not a study input. The strategy's optional `budget_usd` constrains which implementations are accepted during generation; `analysis.budget_usd` evaluates affordability of the resulting inventories without changing them.

### Execution options

The default workflow is `streaming`. `streaming` accepts the existing retention options `retention` (compact by default), `workers`, `batch_size`, `quantile_sample_size`, `spatial`, `detail_ids`, and `retain_metrics`. Each strategy runs sequentially, with scientific evaluation parallelized within each strategy. `--workers` overrides the configured worker count; this is an execution setting, not a change to the scientific experiment. `--resume` verifies the original study plan and inputs, skips verified completed strategies and resumes partial streaming checkpoints. If a strategy failed before its checkpoint existed, use a fresh study directory rather than overwriting incomplete files. Run only one process against a given study directory at a time.

For `workflow: decoupled`, omit `streaming` and optionally specify `gis_tables: true`. This runs generation followed by evaluation for each strategy and retains all physical inventories and individual responses; the current decoupled runners are serial and do not support checkpoint resume. Reuse retained inventories with other models through the lower-level commands. The study wrapper does not change the underlying generation, evaluation, analysis, or seed policies.

## Reporting

The study runner writes `study_manifest.json` after all strategies complete. Keep the entire study directory when archiving a run. The report command reads its saved plan, checks the copies of the study and analysis YAML, verifies expanded inline strategies and checks each child manifest against its recorded hash. The decision analyzer verifies the retained data used in the report. After plotting, the report command checks the study again before publishing `report_manifest.json`.

You can copy a completed version-1 study to a different machine and report from that copy. Install the reporting dependencies there. The original strategy files, scientific inputs and evaluator are needed to run the simulation, while the archived study contains the inputs to reporting. Resuming a streaming run still requires the original live inputs and matching software fingerprint.

The default output tree is:

```text
outputs/study/
  study.yaml
  study_plan.json
  study_manifest.json
  analysis.yaml
  strategy_configs/    # generated only for inline strategies
  runs/
    strategy_A/          # streaming database and summary, or inventories/ + evaluation/
    strategy_B/
  report/
    decision_report.json
    report_manifest.json
    figures/
      plot_index.json
      *.svg
```

All applicable plot families and declared metrics/locations are included by default. Optional `plots` settings in the study YAML select `kinds` (a list), `metric`, and/or `location`. See [graphical reporting](graphical_reporting.md) for available plot types, data requirements and interpretation. Missing or degenerate plots are explained in the plot index; summary-only runs cannot reconstruct statistics not accumulated during simulation. Use a fresh `--output-dir` for an additional report. A report manifest is published only after analysis and plotting finish successfully. An interrupted report can be regenerated in a new report directory.

The [advanced commands guide](advanced_commands.md) explains exactly how the two primary commands delegate to generation, evaluation, streaming, analysis and plotting. For example, use a different analysis configuration on retained decoupled results to change targets or select new objectives; summary-only streaming targets and budgets must match those defined before evaluation. The native `basin-bmp-sim` command remains available and now uses direct annual execution.

See the [East Fork studies](../examples/east_fork/readme.md) for the full stochastic demonstration and a small software smoke study.
