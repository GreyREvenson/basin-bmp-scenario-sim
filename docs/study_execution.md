# Run and report a study

A study compares named BMP implementation strategies under one scientific evaluation definition. `basin-bmp-run` generates physical inventories and evaluates them for each strategy. `basin-bmp-report` reads the completed study, compares the results and writes figures. For installation and a runnable East Fork example, see the [quick start](../readme.md#quick-start).

## Configuration roles and terminology

| File | What to specify |
|---|---|
| `study.yaml` | Name the strategies, inline their physical definitions or reference strategy files, and select the shared evaluation. Choose the workflow, retention, decision criteria and plots here. |
| `evaluation.yaml` | Select the evaluator, declare its inputs, and define metric names, units, locations and paired baselines. Set the scientific experiment, environmental targets and optional per-BMP attribution requests here. |
| `formulation.yaml` | In the bundled East Fork examples, configure the selected scientific model and its parameterization. The evaluation references it through `input_files.model_config`. External evaluators declare their own required assets. |

The study resolves its `evaluation` and `strategy` references relative to the study file. A separate strategy or evaluation file resolves its own asset paths relative to its directory. The bundled formulation resolves its model inputs relative to the formulation file. Command-line paths resolve from the shell's working directory. This lets you invoke an example from elsewhere by supplying the full study path and your chosen output path.

### Inline strategies

For alternatives with a common landscape and cost table, put the shared physical inputs in `strategy_defaults` and the differences in `strategies`. In this excerpt the alternatives use the same costs, with different practice mixes. The [full statistical stochastic study](../examples/east_fork/statistical/stochastic/study.yaml) provides the parcel source, seed and other required defaults.

```yaml
strategy_defaults:
  cost_table: bmp_cost.csv
  # Other shared physical inputs are in the full study.
strategies:
  - name: mixed_300
    max_placements: 300
    practices: [340, 329, 590]
  - name: cover_300
    max_placements: 300
    practices: [340]
```

Each inline field replaces the entire matching default field, including lists and mappings. Integer practice codes receive equal weight. An explicit `default_eligible_cps: selected_practices` applies uniform eligibility wherever that default is used. Inline paths are relative to the study file. The runner writes each expanded strategy with resolved paths to `strategy_configs/<name>.yaml`.

To share a standalone strategy across studies, use an entry containing only `name` and `strategy`. For example, the [statistical deterministic study](../examples/east_fork/statistical/deterministic/study.yaml) references `strategies/cover_20.yaml`, whose `../bmp_cost.csv` refers to the cost table in the parent directory. File-backed entries supply their own complete strategy definitions. Both entry forms can appear in the same study. Strategy names become output directory names and must be unique even when case is ignored. See [physical strategies and cost tables](standalone_generation.md).

### Decisions to make before execution

All strategies share the evaluation's metrics, targets and scientific experiment. A physical strategy's `budget_usd` limits the placements accepted during generation. The study's `analysis.budget_usd` measures the affordability of generated inventories. Put environmental thresholds in `evaluation.yaml` under `targets`. The runner carries them into the generated `analysis.yaml`. To compare strategies on several objectives, define `analysis.objectives` and explicitly set `scientific_comparability_confirmed: true` after checking that the metrics and scientific assumptions are comparable. Pareto analysis requires at least two strategies.

For a comparison of scientific formulations on identical physical inventories, run a decoupled study and evaluate the saved inventories with each evaluation definition. The [advanced commands](advanced_commands.md#reuse-identical-inventories) show how to reuse them.

## Execution and retention

Run `basin-bmp-run STUDY_YAML OUTPUT_DIR` with a new or empty study directory. Strategies run in sequence. The default workflow, `streaming`, can evaluate inventories in parallel within a strategy. `--workers N` overrides the configured streaming worker count.

| Workflow or retention | What is available after execution |
|---|---|
| Streaming, `retention: summary` | Aggregates for all selected inventories and evaluations, plus any requested bounded samples. Use this for questions specified in advance. |
| Streaming, `retention: compact` (default) | Aggregates and individual scalar evaluation records. `streaming.retain_metrics` optionally limits the scalar metrics stored. |
| Streaming, `retention: detailed` | Aggregates, physical inventories and full evaluation records in SQLite. With summary or compact retention, `streaming.detail_ids` can preserve full details for selected inventory IDs. |
| `workflow: decoupled` | Serial generation and evaluation write separate `inventories/` and `evaluation/` directories per strategy. Use these records for new targets or to run another evaluator on the same inventories. Omit the `streaming` block. Set `gis_tables: true` for placement and treatment tables. |

The standard streaming report uses the published summary in every retention mode. Set targets, analysis budget and cost-effectiveness criteria before execution. To include pooled distributions, also set a positive `streaming.quantile_sample_size`. Raw records in compact or detailed runs are available for custom analysis. See [streaming execution](streaming_execution.md).

### Resume an interrupted run

Use `basin-bmp-run STUDY_YAML OUTPUT_DIR --resume` with the original streaming study directory, configuration, inputs and matching software. Resume verifies completed strategies and restarts incomplete strategies from the last committed batch. Use one writer per study directory. If a nonempty partial run has no usable checkpoint, or you change the experiment, use a fresh output directory. Decoupled studies require a fresh run after interruption.

## Reporting

Run `basin-bmp-report OUTPUT_DIR` after the runner publishes `study_manifest.json`. With the reporting dependency installed, you can report from a copy of the entire completed study on another machine. The report reads the saved study and analysis configuration, checks the child manifests and retained results, and publishes `report/report_manifest.json` after analysis and plotting succeed.

| Path inside the completed study | What to look for |
|---|---|
| `study.yaml`, `study_plan.json`, `analysis.yaml` | The study as submitted, its resolved execution plan, and the analysis configuration generated for reporting. Keep these with the run. |
| `runs/<strategy>/` | For streaming, inspect `run_manifest.json` for completed counts and retention, `summary.json` for numerical results, and `stream.sqlite` for checkpoint state and retained records. For decoupled runs, the two child directories each have their own manifest. |
| `report/decision_report.json` | Read each strategy's implementation and scientific summaries, target and budget attainment, and any configured objective comparison. |
| `report/figures/plot_index.json` | Look up SVG filenames, metrics, locations and recorded reasons for skipped plots. |
| `report/report_manifest.json` | Confirms successful reporting and records hashes for the study manifest, decision report and plot index. |

To produce a second report or recover from an interrupted report, supply a new directory with `basin-bmp-report OUTPUT_DIR --output-dir NEW_REPORT_DIR`. The new directory must not already exist. The command uses the study's saved settings. To select different figures from the same numerical results, use the [plotting command](advanced_commands.md#analysis-and-figures). See the [graphical reporting guide](graphical_reporting.md) for interpretation and the [East Fork guide](../examples/east_fork/readme.md) for the four bundled studies.
