# East Fork watershed studies

Use the deterministic statistical study to check installation and compare two cover crop strategies. Use the stochastic statistical study to explore how placement, cost and pollutant response affect the chance of meeting a nitrogen-reduction target. Two smaller studies exercise the PLET/RUSLE formulation on the same watershed.

## Uncertainty-informed water-quality planning tutorial

**Start with the six-evaluation smoke study.** From the repository root, install the model and plotting dependencies with `python -m pip install -e ".[annual]"`. Choose a fresh output directory and run these two commands.

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke_study
basin-bmp-report outputs/east_fork_smoke_study
```

The first command runs both strategies. One allows up to 20 cover crop placements per inventory and the other allows 10. Each strategy file defines 12 possible realizations. The study generates and evaluates only the three inventory IDs selected in `evaluation.yaml` (1, 2 and 3). Scientific inputs and design assumptions are fixed while parcel placement can vary. Each inventory receives one evaluation of annual total nitrogen (TN), total phosphorus (TP) and total suspended solids (TSS) export at outlet `1`.

The second command verifies the completed study and produces its report. Open `outputs/east_fork_smoke_study/report/decision_report.json` and compare each strategy's `decisions.targets` with `decisions.joint_budget_targets`. In the shipped, seeded example, both strategies meet the 100 kg/yr TN reduction target in all three evaluations. Adding the $20,000 budget changes the count to zero of three for the 20-placement strategy and two of three for the 10-placement strategy. Each outcome changes the fraction by one third. This is enough to check the meaning of the two measures.

Open `report/figures/plot_index.json` under the same study directory to find the SVGs by plot type and see why a plot was skipped. The `budget` plot shows attainment at each specified investment level using the ordered placements in an inventory.

## Choose a study

All four studies use the common batch engine with `execution.retention: summary`. The table counts distinct inventories **evaluated per strategy**. Total evaluations are the product of strategies, evaluated inventories per strategy, parameter sets and replicates per set.

| Study configuration | Strategies and maximum placements per inventory | Inventories per strategy | Parameter sets × replicates | Total evaluations | Scientific configuration |
|---|---|---:|---:|---:|---|
| [Statistical, deterministic](statistical/deterministic/study.yaml) | Cover crops, 20 or 10 | 3 of 12 | 1 × 1 | 6 | [Formulation](statistical/deterministic/formulation.yaml) |
| [Statistical, stochastic](statistical/stochastic/study.yaml) | Mixed practices, 100 or 300, and cover crops, 300 | 100 | 5 × 2 | 3,000 | [Formulation](statistical/stochastic/formulation.yaml) |
| [PLET/RUSLE, deterministic](plet_rusle/deterministic/study.yaml) | Cover crops, 20 | 3 | 1 × 1 | 3 | [Formulation](plet_rusle/deterministic/formulation.yaml) |
| [PLET/RUSLE, stochastic](plet_rusle/stochastic/study.yaml) | Cover crops, 20 | 3 | 2 × 2 | 12 | [Formulation](plet_rusle/stochastic/formulation.yaml) |

To run either PLET/RUSLE example, give `basin-bmp-run` its `study.yaml` path from the repository root and a fresh output directory, then give that output directory to `basin-bmp-report`. For example, use `examples/east_fork/plet_rusle/stochastic/study.yaml` and `outputs/plet_stochastic`.

## Stochastic water-quality planning demonstration

The full statistical study compares two questions. At the same mix of practices, what changes when the placement limit rises from 100 to 300? At the same limit of 300, what changes when all placements are cover crops? The mixed strategies give equal practice-selection weights to cover crops (CPS 340), no-till (329) and nutrient management (590). All three strategies use the 2,563-parcel East Fork landscape and draw costs from the local `bmp_cost.csv`.

```bash
basin-bmp-run examples/east_fork/statistical/stochastic/study.yaml outputs/east_fork_study
basin-bmp-report outputs/east_fork_study
```

Each of the 100 physical inventories per strategy is evaluated under five sampled BMP failure probabilities, with two conditional replicates per parameter set. This gives 1,000 scientific evaluations per strategy. The $600,000 comparison budget and the target of a 42,000 kg/yr reduction in annual TN export both apply at the decision stage. The placement cap sets the maximum inventory size. The budget curve uses the last affordable prefix of each inventory's ordered placements and their attributed pollutant reductions.

Open `outputs/east_fork_study/report/figures/plot_index.json`. Look for the `envelope` plots to see the spread of modeled reductions as placement count or cost increases. The `heatmap` shows the fraction meeting each required percentage reduction from its paired baseline across the predefined budgets. To compare the named target across the three strategies, use the `budget` plot and check the evaluation counts in `report/decision_report.json`. These fractions describe model outcomes under the supplied assumptions. The examples use uniform practice eligibility, fixed delivery ratios of one in the statistical inputs, and illustrative costs and targets. A watershed planning estimate would require local evidence for those assumptions and an assessment of sampling variability.

### Run a smaller stochastic preview

1. Copy the entire `examples/east_fork/statistical/stochastic` directory to `local_studies/east_fork_preview` under the repository root. The copied directory should contain `study.yaml`, `evaluation.yaml`, `formulation.yaml` and their assets.
2. In the copied `study.yaml`, change `strategy_defaults.n_realizations` from 100 to 3. In the copied `evaluation.yaml`, change `experiment.parameter_sets` from 5 to 2. Keep `experiment.replicates` at 2.
3. Run and report the copy in a fresh directory.

```bash
basin-bmp-run local_studies/east_fork_preview/study.yaml outputs/east_fork_preview
basin-bmp-report outputs/east_fork_preview
```

The preview evaluates 9 distinct inventories across the three strategies and produces 36 evaluations. It exercises the same placement limits, targets and budget grid as the full demonstration. Use the preview to check how to read the report before running the larger experiment.

### Retain and reuse inventories for formulation comparisons

Each completed study records its resolved plan and completion metadata at the root, with one named ensemble under each `runs/` subdirectory. Reporting reads the saved results. To resume an interrupted study, repeat its run command with `--resume`. To produce another report with the completed study's saved settings, pass a fresh directory with `basin-bmp-report STUDY_DIR --output-dir NEW_REPORT_DIR`.

For a formulation comparison, copy the chosen study and its local inputs. Set `execution.retention` to `detailed`, keep the other execution settings, and run it in a fresh output directory. This saves every evaluated physical inventory in its run database. In a second study, select another compatible evaluation definition and point each `inventory_source` entry to a completed run directory from the first study, such as `outputs/retained_study/runs/up_to_20_placements`. Paths resolve relative to the second study YAML. The second run reads the original placements, designs, costs and IDs; it does not generate replacements. The same workers, batching and resume controls remain available. See the [complete reuse example](../../docs/study_execution.md#reuse-identical-inventories) and [scientific compatibility requirements](../../docs/bundled_models/annual_execution.md#compatible-physical-and-scientific-inputs).

Changing a target or comparison budget can use the existing responses instead of new model evaluations. For a run with complete retained response records, create a separate analysis configuration with `analysis_mode: records`. This supports new scalar target, budget and cost-effectiveness questions and exact distributions for retained metrics. Curve reconstruction additionally requires complete full inventories and their individual BMP contributions or actual modeled sequence states. A new records-analysis `trajectory` block can choose new budgets, count grids and history retention. The default summary analysis uses the original decision settings. See [ensemble analysis](../../docs/ensemble_analysis.md#analyze-completed-runs) for the record requirements and commands.

### Inspect scientific tables and actual ordered effects

For a diagnostic run, copy the entire small `statistical/deterministic`
parameterization directory to `local_studies/east_fork_diagnostics`. In its
`evaluation.yaml`, add `diagnostics: true`. In its `study.yaml`, set
`execution.retention: detailed` and `analysis.analysis_mode: records`. Keep the
existing settings and scientific inputs. Optionally add `history: all` inside
the evaluation's existing `trajectory` block to retain all six ordered paths.

```bash
basin-bmp-run local_studies/east_fork_diagnostics/study.yaml outputs/east_fork_diagnostics
basin-bmp-report outputs/east_fork_diagnostics --diagnostics
```

The report's `diagnostics/index.json` identifies CSV tables for parcel loads,
BMP effects and AFO accounting, with inventory, parameter-set and replicate
identifiers on every row. The retained evaluation also includes actual modeled
outlet values after each original-order BMP. These paths describe the model's
serial response; a reordered plan or arbitrary subset still requires another
evaluation. The [annual diagnostic guide](../../docs/bundled_models/annual_execution.md#scientific-diagnostics)
explains the tables, optional positive outlet-mean references and memory/storage
tradeoffs. Full parcel tables for 3,000 evaluations can be much larger than a
summary report, so choose retained detail to match the planned analysis.

## Inputs and model options

Each parameterization directory contains its own inputs. `study.yaml` defines the management alternatives and analysis, `evaluation.yaml` defines the experiment and metrics, and `formulation.yaml` selects the model settings and scientific data. The deterministic statistical study references reusable strategies under `strategies/`. The other studies write each strategy's settings directly in `study.yaml`, with shared physical inputs under `strategy_defaults`. When copying a study, include the local GeoPackages, CSVs and reference files. See the [configuration guide](../../docs/bundled_models/input_output_reference.md) and [GIS workflow](../../docs/standalone_generation.md).

All four studies include mass-based loading from illustrative animal feeding operations (AFOs). The animal populations and feedlot efficiencies are fixed. The statistical calculations assume their background loads exclude these added sources. The study strategies place field practices. To study a feedlot intervention (CPS 313), specify eligible AFO features and supply the facility cost if the comparison uses cost objectives. See the [AFO input metadata](../../docs/bundled_models/animal_feeding_operations.md) and [feedlot evaluation guide](../../docs/bundled_models/annual_execution.md#animal-feeding-operations-and-features).

The four `formulation.yaml` files contain scientific settings only. Inventory design, selection and costs belong in the strategy inputs; execution and retention belong in the study. PLET/RUSLE also includes an alternative concentration-increment input under `plet_rusle/reference/`; see [alternative AFO configuration](../../docs/bundled_models/animal_feeding_operations.md#bundled-examples-and-inspection).

With the development and annual extras installed, `python -m pytest scripts/test_water_quality_integration.py` checks common field and feedlot inventories across the bundled formulations and exercises generated and saved inventory sources through the common database workflow.
