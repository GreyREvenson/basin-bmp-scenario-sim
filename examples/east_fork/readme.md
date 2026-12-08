# East Fork watershed studies

Use the deterministic statistical study to check installation and compare two cover crop strategies. Use the stochastic statistical study to explore how placement, cost and pollutant response affect the chance of meeting a nitrogen-reduction target. Two smaller studies exercise the PLET/RUSLE formulation on the same watershed.

## Uncertainty-informed water-quality planning tutorial

**Start with the six-evaluation smoke study.** From the repository root, install the model and plotting dependencies with `python -m pip install -e ".[native]"`. Choose a fresh output directory and run these two commands.

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke_study
basin-bmp-report outputs/east_fork_smoke_study
```

The first command runs both strategies. One allows up to 20 cover crop placements per inventory and the other allows 10. Each strategy file defines 12 possible realizations. The study streams only the three IDs selected in `evaluation.yaml` (1, 2 and 3). Scientific inputs and design assumptions are fixed while parcel placement can vary. Each inventory receives one evaluation of annual total nitrogen (TN), total phosphorus (TP) and total suspended solids (TSS) export at outlet `1`.

The second command verifies the completed study and produces its report. Open `outputs/east_fork_smoke_study/report/decision_report.json` and compare each strategy's `decisions.targets` with `decisions.joint_budget_targets`. In the shipped, seeded example, both strategies meet the 100 kg/yr TN reduction target in all three evaluations. Adding the $20,000 budget changes the count to zero of three for the 20-placement strategy and two of three for the 10-placement strategy. Each outcome changes the fraction by one third. This is enough to check the meaning of the two measures.

Open `report/figures/plot_index.json` under the same study directory to find the SVGs by plot type and see why a plot was skipped. The `budget` plot shows attainment at each specified investment level using the ordered placements in an inventory.

## Choose a study

All four studies use summary-only streaming. The table counts distinct inventories **evaluated per strategy**. Total evaluations are the product of strategies, evaluated inventories per strategy, parameter sets and replicates per set.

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

### Streaming and comparing management strategies

Each completed study records its plan and manifest at the root and its strategy outputs under `runs/`. Reporting reads the saved results. To resume an interrupted streaming study, repeat its run command with `--resume`. To produce another report from a completed study, pass a fresh directory with `basin-bmp-report STUDY_DIR --output-dir NEW_REPORT_DIR`.

For a comparison that evaluates identical physical inventories with different scientific formulations, copy a study, set `workflow` to `decoupled` and remove the `streaming` block. Run it in a fresh directory to retain the inventories. Then reuse those inventories with the second evaluation configuration and a compatible scientific landscape. See the [study execution guide](../../docs/study_execution.md), [fixed-inventory evaluation guide](../../docs/bundled_models/annual_execution.md) and [ensemble analysis guide](../../docs/ensemble_analysis.md).

## Inputs and model options

Each parameterization directory contains its own inputs. `study.yaml` defines the management alternatives and analysis, `evaluation.yaml` defines the experiment and metrics, and `formulation.yaml` selects the model settings and scientific data. The deterministic statistical study references reusable strategies under `strategies/`. The other studies define strategies inline. When copying a study, include the local GeoPackages, CSVs and reference files. See the [configuration guide](../../docs/bundled_models/input_output_reference.md) and [GIS workflow](../../docs/standalone_generation.md).

All four studies include mass-based loading from illustrative animal feeding operations (AFOs). The animal populations and feedlot efficiencies are fixed. The statistical calculations assume their background loads exclude these added sources. The study strategies place field practices. To study a feedlot intervention (CPS 313), specify eligible AFO features and supply the facility cost if the comparison uses cost objectives. See the [AFO input metadata](../../docs/bundled_models/animal_feeding_operations.md) and [feedlot evaluation guide](../../docs/bundled_models/annual_execution.md#animal-feeding-operations-and-features).

The same four `formulation.yaml` files support native annual runs with feedback between placement and response. Their native placement settings apply to that workflow. PLET/RUSLE also includes an alternative concentration-increment input under `plet_rusle/reference/`. See the [native commands](../../docs/study_execution.md) and [alternative AFO configuration](../../docs/bundled_models/animal_feeding_operations.md#bundled-examples-and-inspection).

With the development and native extras installed, `python -m pytest scripts/test_water_quality_integration.py` checks common field and feedlot inventories across the bundled formulations and exercises streaming and decoupled analysis.
