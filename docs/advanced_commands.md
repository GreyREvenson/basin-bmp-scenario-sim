# Advanced execution: decompose the two study commands

[Study execution](study_execution.md) | [Documentation index](index.md)

The normal user interface is:

```bash
basin-bmp-run study.yaml outputs/study
basin-bmp-report outputs/study
```

The commands are orchestration wrappers, not new simulation or analysis algorithms. Use the commands below when you need to generate inventories without an evaluator, reuse the same inventories across formulations, change post-processing settings, or execute one strategy separately. All paths in this guide are from the repository root; relative paths inside YAML files are resolved relative to those files. Install `.[reporting]` for graphics and `.[native]` for the bundled annual models and GIS support. Use fresh output directories.

## Decoupled execution

For `workflow: decoupled`, `basin-bmp-run` executes the following two steps for **each** strategy in the study. The illustrative recharge study uses `examples/independent/strategy.yaml` and `examples/independent/experiment.yaml`:

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/manual/inventories
basin-bmp-evaluate examples/independent/experiment.yaml outputs/manual/inventories outputs/manual/experiment
```

Add `--gis-tables` to generation to obtain normalized placement and treatment CSVs. The generator can be used alone; the evaluator consumes verified, completed inventories without regenerating them. In the two-command interface these directories would instead be `runs/<strategy>/inventories` and `runs/<strategy>/evaluation` inside the study directory. Generation and evaluation each publish their own manifests. The individual commands do not publish a complete study manifest; `basin-bmp-report` requires an orchestrated, completed study, so report manual runs with the analyzer and plotter below.

### Reuse identical inventories

To evaluate the deterministic recharge configuration against those same physical inventories, additionally run:

```bash
basin-bmp-evaluate examples/independent/evaluation.yaml outputs/manual/inventories outputs/manual/evaluation
```

The crossed experiment gives 144 evaluations and the fixed scientific configuration gives 12. A water-quality structural comparison works similarly: generate inventories once from a compatible clipped landscape, then evaluate them with each formulation's evaluation YAML, for example `examples/east_fork/statistical/deterministic/evaluation.yaml` and `examples/east_fork/plet_rusle/deterministic/evaluation.yaml`. For a structural comparison, reuse the physical records and align metric definitions, spatial and temporal support, baselines and relevant forcing. Each formulation defines its own parameters. A paired comparison of individual responses additionally requires a defensible pairing of scientific conditions and compatible evaluation identifiers. Identical seeds alone cannot establish shared forcing. See [scientific compatibility](bundled_models/independent_inventory.md).

## Streaming execution

For `workflow: streaming`, `basin-bmp-run` invokes `basin-bmp-stream` once per strategy instead of the two decoupled commands. The supplied independent study is equivalent to this manual run:

```bash
basin-bmp-stream examples/independent/strategy.yaml examples/independent/experiment.yaml outputs/manual/stream --retention summary --workers 2 --quantile-sample-size 144 --budget-usd 1500 --cost-effectiveness recharge_volume basin increase
```

The full East Fork stochastic study defines three inline strategies sharing one evaluation YAML. The study runner expands each inline definition to `strategy_configs/<name>.yaml` in its output directory, with absolute source paths and the original parameter choices. Use the expanded strategy file from a prepared/completed study for individual execution, or write a standalone strategy YAML with the same defaults and overrides (see [study execution](study_execution.md#inline-strategies)). For example, after the study in the README has run, repeat its first strategy manually with:

```bash
basin-bmp-stream outputs/east_fork_study/strategy_configs/mixed_100.yaml examples/east_fork/statistical/stochastic/evaluation.yaml outputs/manual/mixed_100 --retention summary --workers 2 --batch-size 8 --quantile-sample-size 1000 --budget-usd 600000 --cost-effectiveness TN_export 1 decrease
```

The study settings correspond to the lower-level flags:

| Study setting | Individual command flag |
|---|---|
| `streaming.retention` | `--retention summary`, `compact` or `detailed` |
| `streaming.workers` | `--workers N` |
| `streaming.batch_size` | `--batch-size N` |
| `streaming.quantile_sample_size` | `--quantile-sample-size N` |
| `streaming.spatial: false` | `--no-spatial` |
| `streaming.retain_metrics` | repeat `--retain-metric NAME` (compact only) |
| `streaming.detail_ids` | repeat `--detail-id ID` |
| `analysis.budget_usd` | `--budget-usd AMOUNT` |
| `analysis.cost_effectiveness` | `--cost-effectiveness METRIC LOCATION DIRECTION` (paired change) |
| `gis_tables: true` (decoupled) | `basin-bmp-generate ... --gis-tables` |

Use `--resume` on the original streaming command with unchanged scientific and retention settings after an interruption. See [streaming execution](streaming_execution.md) for storage and recovery details. Full study resume additionally checks the study plan and completed strategies. Summary-only runs require targets, budget and cost-effectiveness to be specified before simulation; they cannot reconstruct omitted information.

## Analysis and figures

`basin-bmp-report` verifies the complete study and runs the analyzer followed by the plotter. For an already completed orchestrated study, the generated `analysis.yaml` can be used directly for separate post-processing:

```bash
basin-bmp-analyze outputs/study/analysis.yaml outputs/manual_report/decision_report.json
basin-bmp-plot outputs/manual_report/decision_report.json outputs/manual_report/figures
```

If executing the individual simulation commands instead, write an analysis YAML pointing to the completed run directories. For example, save this as `outputs/manual/analysis.yaml` after the manual decoupled and streaming recharge runs above:

```yaml
schema_version: 1
strategies:
  - name: decoupled
    inventory_dir: inventories
    evaluation_dir: experiment
  - name: streamed
    stream_dir: stream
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

Use the exact target definitions in the evaluation YAML (including names, supports and thresholds) for a streaming comparison. Run `basin-bmp-analyze outputs/manual/analysis.yaml outputs/manual_report/decision_report.json` and the plot command above. Report locations must be outside all input directories. To restrict plots, repeat `--kind` and optionally specify `--metric` and `--location`:

```bash
basin-bmp-plot outputs/manual_report/decision_report.json outputs/manual_report/selected --metric recharge_volume --location basin --kind distribution --kind variance
```

These switches correspond to `plots.kinds`, `plots.metric`, and `plots.location` in the study YAML. See [ensemble analysis](ensemble_analysis.md) and [graphical reporting](graphical_reporting.md). Manual analysis and plotting do not publish the study report manifest; individual commands still verify their input artifacts. Decoupled records support new target definitions after execution; summary-only streaming requires the definitions used during execution.

## Native coupled execution is a separate workflow

The native sequential annual workflow has its own execution and output format. If needed, run its native YAML directly:

```bash
basin-bmp-sim examples/east_fork/statistical/deterministic/formulation.yaml --outputs outputs/native_statistical
basin-bmp-sim examples/east_fork/plet_rusle/stochastic/formulation.yaml --outputs outputs/native_plet
```

The native workflow generates its own scientific tables, sequential trajectories and original graphs. Consult [native configuration](bundled_models/configuration.md), [native output reference](bundled_models/input_output_reference.md) and [direct annual execution](bundled_models/annual_execution.md).

All CLI commands offer `--help`. Module equivalents for the independent stages are `basin_bmp_sim.execution.generate_inventory`, `evaluate_inventory`, `stream_inventory`, `analyze_inventory`, and `plot_inventory`, invoked with `python -m` and the same arguments. The study wrappers are also accessible with `python -m basin_bmp_sim.execution.study run ...` or `report ...`.
