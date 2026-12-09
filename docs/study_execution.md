# Run, retain and report studies

[README](../readme.md) · [Inventory generation](standalone_generation.md) · [Model integration](model_integration.md) · [Ensemble analysis](ensemble_analysis.md)

A study compares named inventory ensembles under one scientific evaluation definition. Each ensemble can be generated from an implementation strategy or read from saved inventories. The reporter verifies the completed study, analyzes outcomes and writes figures using the saved settings.

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent_study
basin-bmp-report outputs/independent_study
```

Use a new or empty run directory. Install `.[reporting]` for figures and `.[native]` for the bundled annual formulations and GIS preparation. The [independent tutorial](../examples/independent/readme.md) and [East Fork examples](../examples/east_fork/readme.md) provide runnable studies. All commands offer `--help`.

## Configuration roles

| Configuration | Scope |
|---|---|
| `study.yaml` | Named inventory sources, shared evaluation, execution, retention, analysis settings and plots. |
| Strategy YAML | Parcel/feature domain, eligibility, selection, designs, costs, inventory count and physical RNG seed. |
| Saved inventory directory | Completed inventory records, their original IDs/seeds/designs/costs, resolved physical domain and verified manifest. |
| `evaluation.yaml` | Evaluator, scientific inputs, metrics, parameter sets, response replicates, targets and optional BMP attribution. |
| Bundled `formulation.yaml` | Scientific equations and input parameterization, referenced through `input_files.model_config`. Custom evaluators define their own assets. |

A study requires `schema_version: 1`, `evaluation` and a nonempty `strategies` list. Optional fields are `strategy_defaults`, `workflow`, `streaming`, `gis_tables`, `analysis` and `plots`. Paths resolve relative to the file declaring them. Inline strategies use the study directory. CLI paths resolve from the working directory.

### Inline and file-backed strategies

Use `strategy_defaults` for shared physical inputs and override whole fields within each named strategy. This excerpt assumes the remaining required inputs appear in the defaults.

```yaml
strategy_defaults:
  cost_table: bmp_cost.csv
strategies:
  - name: mixed_300
    max_placements: 300
    practices: [340, 329, 590]
  - name: cover_300
    max_placements: 300
    practices: [340]
```

Overrides replace complete lists/mappings without recursive merging. Integer practice codes receive equal weights. Within an inline parcel source, `default_eligible_cps: selected_practices` explicitly assigns uniform eligibility to the selected codes. The runner saves expanded definitions with resolved paths in `strategy_configs/<name>.yaml`.

File-backed entries contain only `name` and `strategy`, for example `{name: cover, strategy: strategies/cover.yaml}`. They supply complete independent definitions and can coexist with inline entries. Names become output directories and must be unique ignoring case. They start with an alphanumeric character, contain only alphanumeric characters, `_` or `-`, and cannot be Windows reserved device names. See the [strategy schema](standalone_generation.md#strategy-configuration).

### Saved inventory entries

Use `{name: cover, inventory_source: inventories/cover}` to evaluate an existing ensemble through the streaming runner. The path resolves relative to the study YAML and must identify a completed standalone inventory directory or a completed streaming directory that retained full inventories. It cannot be combined with `strategy` or inline generation fields in the same entry. `strategy_defaults` applies only to inline generated strategies. Generated and saved entries may coexist in a streaming study; saved entries are not accepted with `workflow: decoupled`.

The runner reads the saved placements, designs, costs and original IDs. It never regenerates them or requires their original GIS/cost files. Those files are still required when independently declared as scientific evaluator assets. Detailed streaming retention saves every evaluated inventory; summary/compact runs can supply only the inventories explicitly retained with `detail_ids`. A directory without retained inventories is not an inventory source.

By default, every available saved inventory is evaluated. IDs can have gaps and are never renumbered. An explicit `experiment.inventory_ids` must be available in every selected source; an absent ID is an error. See the [complete reuse example](#reuse-identical-inventories).

### Analysis settings before execution

All strategies share the evaluation's metrics, experiment and targets. Set environmental thresholds in `evaluation.yaml` under `targets`. The runner copies them to the generated `analysis.yaml`. Physical `budget_usd` controls accepted placements. Study `analysis.budget_usd` assesses affordability of completed inventories.

Set `analysis.cost_effectiveness` for a declared metric, location, quantity and direction. Multiple `analysis.objectives` support Pareto comparisons when at least two strategies are present and `scientific_comparability_confirmed: true` records an explicit compatibility check. `pareto_significant_digits` optionally sets comparison precision from 1 to 17. See [ensemble analysis](ensemble_analysis.md) for interpretation and full schemas.

Set `plots.kinds`, `plots.metric` and `plots.location` to select figures. Streaming targets, budget and cost-effectiveness must be defined before execution because standard reports use the saved online summary in every retention mode. For pooled distribution plots, request positive `streaming.quantile_sample_size`.

## Source, execution and retention

Choose the physical source separately from execution and retention. A generated strategy defines how to obtain inventories; a saved source fixes their existing physical/economic content. The default `workflow: streaming` evaluates either source with checkpointing and optional worker processes. Retention determines what the new run saves. Source type does not select its retention mode.

Named sources execute sequentially. `basin-bmp-run ... --workers N` overrides the streaming worker count within each source. The separate `workflow: decoupled` continues to generate inventory files and then evaluate them serially.

| Mode | Retained results |
|---|---|
| Streaming `summary` | Aggregates and any requested bounded samples. |
| Streaming `compact` (default) | Aggregates and scalar evaluation records. `retain_metrics` may restrict stored metrics. |
| Streaming `detailed` | Aggregates, inventories and full evaluation records in SQLite. |
| `workflow: decoupled` | Separate `inventories/` and `evaluation/` directories per generated strategy, produced serially. These support new post hoc analysis criteria. Saved inventories can also be evaluated directly with `basin-bmp-evaluate`. |

With summary or compact retention, `streaming.detail_ids` preserves full details for selected inventory IDs. Compact `retain_metrics` affects saved scalar records, not computed summaries. For decoupled studies, omit the entire `streaming` block and optionally set `gis_tables: true`. Omit `gis_tables` for streaming.

If `experiment.inventory_ids` selects a subset, streaming generates or reads only those inventories for evaluation and uses them as the physical denominator; the saved source is still integrity-checked as a whole. Every selected inventory is evaluated for every parameter set and replicate. Costs and implementation count once per inventory, while scientific and joint outcome summaries count evaluations. Saving only summaries in the new run does not remove or modify its saved input ensemble.

## Streaming storage and recovery

A streaming run contains `strategy.yaml`, `evaluation.yaml`, self-contained `resolved_strategy.yaml`, and `stream.sqlite`. For a saved source, the physical configuration snapshots come from that source; its records remain authoritative. Completion publishes `summary.json` and `run_manifest.json`, including sampled parameters, source/software fingerprints, seed policies, retention and output hashes. Saved-source runs also bind the input ensemble identity and selected original IDs. SQLite keeps checkpoint state and optional scalar/inventory records in separate tables.

Online summaries include means, sample standard deviations, extrema, practice counts, stop reasons, spatial implementation/treatment frequencies including zeros, target attainment, joint budget/target attainment, and requested cost-effectiveness. Unknown costs remain unknown, with lower/upper budget-attainment bounds. Balanced crossed designs also support conditional statistics and four descriptive finite-grid variance components. Per-inventory scientific summaries are not stored. These components do not provide population variance estimates or dependence-aware confidence intervals.

Pooled 5th/50th/95th percentiles use a bounded reproducible reservoir independent of scientific RNG. They are exact when all observations fit and approximate otherwise. Method and sample size are recorded. Conditional and cost quantiles are not computed online. Results reduce in inventory-ID order, with possible minor floating-point differences from array-based summaries.

The standard analyzer always reads the verified published summary, so its targets, budget and cost-effectiveness must match the run. Compact/detailed records support custom analyses through verified incremental readers.

```python
from basin_bmp_sim.outputs.streaming import (
    iter_retained_evaluations, iter_retained_inventories,
)
for row in iter_retained_evaluations("outputs/stream"):
    pass
for inventory in iter_retained_inventories("outputs/stream"):
    pass
```

Check the manifest for metric/inventory subsets before treating retained records as a complete ensemble. Use decoupled directories for new target definitions through the standard analysis CLI.

### Parallel execution and checkpoints

Each spawned worker receives the physical source and prepares one evaluator per parameter set. Generated sources prepare a strategy; saved sources read verified inventories. Evaluators must reset mutable state, use declared inputs and supplied RNG, and be safe in independent worker sessions. Factories must be importable. Parallel Python entry points require an `if __name__ == "__main__":` guard.

The parent commits accumulators and retained rows together once per batch. Inventory seeds are addressed directly, and the parent reduces results in ID order. Failed/uncommitted batches are recomputed with their original seeds. Configuration, landscape, scientific assets and discoverable software are checked at batch boundaries. A detected change invalidates the checkpoint even if inputs are later restored.

Resume the original streaming study with unchanged sources and matching software. A saved-source run requires its saved ensemble to remain available; it does not require the earlier GIS/cost files used to generate that ensemble.

```bash
basin-bmp-run study.yaml outputs/study --resume
```

Worker count and batch size may change, while scientific inputs and retention settings must remain unchanged. Use one writer per directory. Resume verifies completed strategies and restarts incomplete ones at committed boundaries. If computation completed but manifest publication failed, it verifies the checkpoint and finishes publication. Already published runs are checked against database identity, counts, configuration snapshots and summary. Failure before a usable checkpoint requires a fresh directory. Decoupled workflows have no resume.

Memory scales with prepared strategy/model state per worker and parameter set, metric/spatial support, reservoirs and one batch of results. Smaller batches reduce memory and recomputation but increase repeated asset-hashing overhead. Compact/detailed storage grows with retained records. Summary mode avoids per-evaluation storage. Exact external-storage quantiles and broader performance benchmarking remain outside the implemented workflow.

## Reporting completed studies

`basin-bmp-report OUTPUT_DIR` requires the completed `study_manifest.json`. It verifies saved configuration, child manifests and retained results, then publishes a report after analysis and plotting succeed. Reporting a copy of the entire completed study is supported with the reporting dependency installed.

| Path within the study | Purpose |
|---|---|
| `study.yaml`, `study_plan.json`, `analysis.yaml` | Submitted configuration, resolved execution plan and generated analysis configuration. |
| `runs/<strategy>/` | Streaming manifest, summary and SQLite, or decoupled `inventories/` and `evaluation/` children. |
| `report/decision_report.json` | Implementation/scientific summaries, target/budget attainment and requested objective comparisons. |
| `report/figures/plot_index.json` | Figure filenames, supports and reasons for skipped plots. |
| `report/report_manifest.json` | Report completion and hashes of the study manifest, decision report and plot index. |

For a second report or an interrupted reporting attempt, use `basin-bmp-report OUTPUT_DIR --output-dir NEW_REPORT_DIR`. That directory must not exist. The reporter uses saved study settings. Use the individual plot command below for a different figure selection.

## Individual commands

These commands expose the same generation, evaluation and analysis stages used by study orchestration. Manual runs publish stage manifests, so analyze them directly rather than passing them to the study reporter.

### Decoupled execution

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/manual/inventories
basin-bmp-evaluate examples/independent/experiment.yaml outputs/manual/inventories outputs/manual/experiment
```

Generation can run alone. Add `--gis-tables` for normalized CSV exports. The illustrative experiment evaluates 12 inventories with 3 parameter sets and 4 replicates, yielding 144 evaluations.

### Reuse identical inventories

The streaming runner can reuse the inventory directory generated above while retaining its parallelism, checkpointing and summary options.

```bash
basin-bmp-stream outputs/manual/inventories examples/independent/experiment.yaml outputs/manual/reused_stream --source-kind inventory --retention summary --workers 2 --quantile-sample-size 144
```

To orchestrate the same operation as a study, save the following as `reuse_study.yaml` in the repository root after running the generation command above:

```yaml
schema_version: 1
workflow: streaming
evaluation: examples/independent/experiment.yaml
strategies:
  - name: fixed_inventory_ensemble
    inventory_source: outputs/manual/inventories
streaming:
  retention: summary
  workers: 2
  batch_size: 4
  quantile_sample_size: 144
plots:
  kinds: [distribution, variance]
  metric: recharge_volume
  location: basin
```

```bash
basin-bmp-run reuse_study.yaml outputs/reused_study
basin-bmp-report outputs/reused_study
```

The study evaluates the same 12 inventories with three parameter sets and four replicates, yielding 144 evaluations. To use a completed streaming source, set `inventory_source` to its run directory, such as `outputs/earlier_study/runs/cover`. Only its retained full inventories are available, with their original IDs; compact scalar evaluation records alone cannot reconstruct them. Preserve each source directory for verification and resume.

The serial file-based evaluator remains useful when separate result files and exact post hoc summaries are wanted:

```bash
basin-bmp-evaluate examples/independent/evaluation.yaml outputs/manual/inventories outputs/manual/evaluation
```

This fixed scientific configuration evaluates the same 12 inventories once each. For structural comparisons, repeat either execution mode with each compatible formulation's YAML and a new output directory. Align metrics, units, spatial/temporal supports, baselines and relevant forcing. Parameters remain formulation-specific. Paired response comparisons also require defensible scientific pairing and compatible evaluation identifiers. Equal seeds alone do not establish shared forcing.

### Single-strategy streaming

```bash
basin-bmp-stream examples/independent/strategy.yaml examples/independent/experiment.yaml outputs/manual/stream --retention summary --workers 2 --quantile-sample-size 144 --budget-usd 1500 --cost-effectiveness recharge_volume basin increase
```

An expanded `strategy_configs/<name>.yaml` from a prepared study can also serve as the physical input. Append `--resume` to recover a single-strategy streaming run under the same rules described above.

| Study setting | Command flag |
|---|---|
| Strategy source / `inventory_source` | `--source-kind strategy` (default) / `--source-kind inventory` |
| `streaming.retention` | `--retention summary`, `compact` or `detailed` |
| `streaming.workers` | `--workers N` |
| `streaming.batch_size` | `--batch-size N` |
| `streaming.quantile_sample_size` | `--quantile-sample-size N` |
| `streaming.spatial: false` | `--no-spatial` |
| `streaming.retain_metrics` | Repeat `--retain-metric NAME` (compact only). |
| `streaming.detail_ids` | Repeat `--detail-id ID`. |
| `analysis.budget_usd` | `--budget-usd AMOUNT` |
| `analysis.cost_effectiveness` | `--cost-effectiveness METRIC LOCATION DIRECTION` for paired change. |
| Decoupled `gis_tables: true` | `basin-bmp-generate ... --gis-tables` |

### Analysis and figures

For an orchestrated study, use its generated analysis configuration.

```bash
basin-bmp-analyze outputs/study/analysis.yaml outputs/manual_report/decision_report.json
basin-bmp-plot outputs/manual_report/decision_report.json outputs/manual_report/figures
```

For manual runs, write an analysis YAML relative to their parent directory. The following compares the decoupled and streaming runs above.

```yaml
schema_version: 1
strategies:
  - {name: decoupled, inventory_dir: inventories, evaluation_dir: experiment}
  - {name: streamed, stream_dir: stream}
budget_usd: 1500
cost_effectiveness:
  metric: recharge_volume
  location: basin
  quantity: change
  direction: increase
targets:
  - name: recharge_goal
    metric: recharge_volume
    location: basin
    quantity: change
    operator: '>='
    threshold: 100
```

Streaming comparisons must use exactly the targets used during evaluation, including names, supports and thresholds. Keep report destinations outside input directories. Plot selections map to the study's `plots` fields.

```bash
basin-bmp-plot outputs/manual_report/decision_report.json outputs/manual_report/selected --metric recharge_volume --location basin --kind distribution --kind variance
```

Individual commands verify their inputs but do not publish a study report manifest. See [ensemble analysis](ensemble_analysis.md) for result interpretation and attribution assumptions.

### Native annual execution

The bundled sequential annual runner has its own output/replay formats, seed policies and stopping behavior.

```bash
basin-bmp-sim examples/east_fork/statistical/deterministic/formulation.yaml --outputs outputs/native_statistical
```

See [annual execution](bundled_models/annual_execution.md) and [native outputs](bundled_models/input_output_reference.md). Independent stage commands also run as `python -m basin_bmp_sim.execution.generate_inventory`, `evaluate_inventory`, `stream_inventory`, `analyze_inventory`, or `plot_inventory`. Study wrappers run as `python -m basin_bmp_sim.execution.study run ...` or `report ...`.

## Run integrity and provenance

Keep input configurations, saved inventory sources, GIS identifiers, scientific assets, software and seeds immutable throughout execution. Output paths must not overlap inputs or protected source/SQLite-companion paths. Generation records strategy, source and inventory hashes. Saved-source execution verifies the completed source and its inventories before evaluation and checks for changes during the run; it uses the source's resolved physical snapshot rather than reopening original generation dependencies. Evaluation records its own configuration, assets, factory identity when discoverable, software, seeds and output hashes. GeoPackage preparation rejects active journals and saves the resolved physical strategy.

Analyze only runs marked complete and verify hashes after transfer or archival. Preserve manifests with results, original input layouts, model versions, external executables and dependency/environment information. External evaluators must declare assets in `input_files`. Bundled annual evaluators also discover inputs from their formulation YAML. Hashing does not cover undeclared dependencies or changes made and reversed between checks and is not a filesystem snapshot.

Record scientific assumptions, metric definitions, parameter classifications and sampling scopes. Reusing physical inventories holds implementation fixed. Common seeds alone do not align scientific forcing across changed code or RNG policies. More evaluations reduce Monte Carlo estimation error without automatically reducing uncertainty about the real system.

Native annual runs require fresh directories and use separate replay artifacts. Historical selected-backend checkpoints cannot resume through the current study workflow. Completed historical annual result-v2 files remain readable by the [bundled analysis tools](bundled_models/ensemble_analysis.md). See [development and migration](development.md) for compatibility details.
