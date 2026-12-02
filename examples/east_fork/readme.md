# East Fork watershed studies

[Main README](../../readme.md) | [Configuration](../../docs/bundled_models/configuration.md)

All commands below are run from the repository root after `python -m pip install -e ".[native]"`.
There is one self-contained primary input set per formulation and parameterization. Each contains its own physical, scientific, and economic inputs; no common input directory is required.

```text
east_fork/
  statistical/
    deterministic/      # fixed scientific and cost inputs
    stochastic/         # stochastic scientific and cost inputs
  plet_rusle/
    deterministic/      # fixed scientific and cost inputs
    stochastic/         # stochastic scientific and cost inputs
    reference/          # PLET workbook and alternative concentration-increment AFO input
```

Each of the four parameterization directories has the same layout (with `huc_parameters.gpkg` only for PLET/RUSLE):

```text
<parameterization>/
  study.yaml
  evaluation.yaml
  formulation.yaml
  domain.gpkg
  parcels.gpkg
  outlets.gpkg
  huc_parameters.gpkg   # PLET/RUSLE only
  bmp_efficiency.csv
  bmp_cost.csv
  field_practice_weights.csv
  animal_operations.gpkg
  excretion_factors.csv
  strategies/          # optional; deterministic statistical example
  reference/
    BMP Efficiency References Doc 082023.pdf
```

Boundary, outlet, field-practice weight and reference files are intentionally duplicated so that each primary input set is easy to copy and modify independently. The cost and excretion tables are the corresponding deterministic or stochastic versions, also copied into each directory. If you intend to compare formulations on an identical landscape, keep their parcel geometry, domain, and drainage relationships compatible. Edits to one copy do not propagate to the others.

`study.yaml` specifies the management alternatives, execution and analysis. `formulation.yaml` specifies the scientific model formulation and its parameterization; `evaluation.yaml` defines the uncertainty experiment and refers to that formulation. Scientific assets are discovered from the formulation YAML and fingerprinted automatically. The same local `bmp_cost.csv` supplies costs to the native and independent workflows. AFO inputs are part of every primary configuration, with mass-based loading (Option A) in both formulations. Fixed AFO field counts use the original median, nearest eligible field selection and fixed reference excretion means; stochastic inputs retain the original field-count distribution and reference excretion uncertainty. The supplied animal populations and feedlot efficiencies remain fixed in both parameterizations. These inputs are illustrative, not surveyed AFOs or calibrated watershed data. Statistical background loads are assumed to exclude the added sources; this is not independently established. See [AFO input metadata](../../docs/bundled_models/afo_example_metadata.md).

The primary studies compare costed field practices. CPS 313 (feedlot waste storage) is available to the scientific evaluator, but excluded from native selection via zero weight and from costed study strategies because no facility cost estimate is supplied. To evaluate a feedlot intervention, declare eligible AFO features (ID, host PID, area) in a strategy and use `design_family: feature`; specify a defensible project or dimension-based cost, or leave cost unknown and omit Pareto/cost objectives. See [fixed-inventory AFO evaluation](../../docs/bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices). AFO sources remain active even when no feedlot BMP is placed.

Use the two primary commands for each study, selecting a new output directory. The [advanced commands guide](../../docs/advanced_commands.md) explains individual stages, reuse of physical inventories and the separate feedback-dependent native interface.

| Model formulation and parameterization | Study configuration | Scientific configuration |
|---|---|---|
| Statistical, deterministic | `statistical/deterministic/study.yaml` | `statistical/deterministic/formulation.yaml` |
| Statistical, stochastic | `statistical/stochastic/study.yaml` | `statistical/stochastic/formulation.yaml` |
| PLET/RUSLE, deterministic | `plet_rusle/deterministic/study.yaml` | `plet_rusle/deterministic/formulation.yaml` |
| PLET/RUSLE, stochastic | `plet_rusle/stochastic/study.yaml` | `plet_rusle/stochastic/formulation.yaml` |

For example, to run the small PLET/RUSLE stochastic study:

```bash
basin-bmp-run examples/east_fork/plet_rusle/stochastic/study.yaml outputs/plet_stochastic
basin-bmp-report outputs/plet_stochastic
```

The PLET/RUSLE studies are small checks (three fixed-science evaluations or twelve stochastic evaluations), not equivalent in size to the full statistical demonstration. Deterministic *scientific* inputs do not imply deterministic placement: the fixed-science studies retain placement variability, with fixed design and cost inputs. For a fully deterministic native run, consult its formulation YAML flags. To use fixed scientific inputs with uncertain placement, select the deterministic study rather than a separate semi-stochastic scientific input set.

## Stochastic water-quality planning demonstration

Use this example to explore the relationship between implementation effort, investment, uncertain environmental responses and likelihood of achieving a target. It uses the distributed **stochastic statistical** input dataset (2,563 parcels), rather than the fixed scientific inputs in the smoke test below. The demonstration compares:

| Strategy | Maximum placements | Eligible practices (illustrative relative weights) |
|---|---:|---|
| `mixed_100` | 100 | Cover crops (340), no-till (329), nutrient management (590), equal weights |
| `mixed_300` | 300 | Same mixed strategy |
| `cover_300` | 300 | Cover crops only |

Each strategy generates 100 inventories, evaluated under five sampled failure-probability parameter sets and two conditional scientific repetitions: 1,000 evaluations per strategy (3,000 overall). These are teaching ensemble sizes, not evidence of convergence or independent observations. The distributed pollutant load-rate and BMP efficiency distributions are reused, and cost components are read directly from `statistical/stochastic/bmp_cost.csv` (costs are specified in USD/ha). Delivery ratios are still fixed at one in the supplied dataset; no empirical delivery-ratio distributions have been invented. The parcel layer does not provide verified practice-specific eligibility, so the demonstration retains the explicit uniform eligibility assumption. It is not an adoption forecast, calibrated scientific assessment or regulatory recommendation.

The illustrative TN target is 42,000 kg/yr of delivered reduction, with a $600,000 comparison budget. The target was chosen to span the response range in a small preliminary experiment, not as a recommended watershed target. The response grid spans multiple investment levels and percentage reductions of the *paired modeled baseline*; it is not tied to just one target. Costs represent the supplied practice component assumptions, not a complete discounted life-cycle economic analysis. The generation cap, not a hard budget, controls the complete inventories; each plotted budget uses the last affordable attributed prefix. Percentile envelopes use all 1,000 evaluations at these settings, with a bounded capacity of 1,000. Larger runs can use approximate envelopes without retaining every result.

Run all simulations, then generate the complete report and all applicable graphs:

```bash
basin-bmp-run examples/east_fork/statistical/stochastic/study.yaml outputs/east_fork_study
basin-bmp-report outputs/east_fork_study
```

The first command runs the three strategies into `runs/` within the study output directory. The second verifies the completed runs and produces `report/decision_report.json` and `report/figures/plot_index.json` plus SVG figures. No scientific evaluation is repeated by reporting. A completed study also contains its original `study.yaml`, the generated `analysis.yaml`, and a plan and manifest with hashes. Use `--resume` with the first command after interruption; use `--workers 4` to change the streaming worker count without editing YAML. To produce another report, give `basin-bmp-report` a new `--output-dir`.

For a smaller exploratory run, copy the entire `statistical/stochastic/` parameterization folder, reduce `strategy_defaults.n_realizations` in `study.yaml` and `experiment.parameter_sets` / `experiment.replicates` in `evaluation.yaml`, and use the copied `study.yaml` with a fresh output directory. The three strategy alternatives are defined inline in the master study; the small deterministic statistical study demonstrates optional reusable strategy files. Keep the scientific experiment consistent across strategies. For substantive analyses investigate convergence and reconsider the illustrative scientific assumptions. The full stochastic example is not part of the ordinary regression suite.

Use `workflow: decoupled` instead of `streaming` in the study YAML and remove its `streaming:` block (optionally set `gis_tables: true`) to retain complete inventories and evaluation records. The same two commands work; see [study execution](../../docs/study_execution.md) for options and limitations. The lower-level commands remain available when reusing inventories with alternative scientific formulations.

## Uncertainty-informed water-quality planning tutorial

**Small software smoke test.** This end-to-end example illustrates how a stakeholder could investigate the likelihood of meeting an annual nitrogen-load reduction objective within an implementation budget under uncertainty. The landscape contains real East Fork parcel geometry, but the scientific coefficients, selection rules, costs and targets are illustrative. Do not interpret its numerical results as a calibrated watershed assessment or an actual adoption forecast.

Run the small two-strategy software check using the same interface:

```bash
basin-bmp-run examples/east_fork/statistical/deterministic/study.yaml outputs/east_fork_smoke_study
basin-bmp-report outputs/east_fork_smoke_study
```

The two strategies generate up to 20 or 10 cover crop implementations per inventory. Each has 12 generated inventories, but the evaluation selects only IDs 1–3 under one fixed scientific parameter set and one repetition (three scientific evaluations per strategy, six overall). The study uses the clipped parcel domain, delivery network and paired modeled TN, TP and TSS predictions at outlet `1` in kg/yr. The target is a 100 kg/yr paired nitrogen reduction, with a $20,000 comparison budget. These targets and uniform eligibility assumptions are illustrative. With streaming, only the evaluated inventories are generated. See [uncertainty experiments](../../docs/uncertainty_experiments.md) and [ensemble analysis](../../docs/ensemble_analysis.md) for interpretation.

### Streaming and comparing management strategies

The study defaults to summary-only streaming. The comparison uses verified summaries and the decision definitions fixed at execution time; it is not optimization or a paired significance test. To use the decoupled workflow instead, select `workflow: decoupled`, remove the `streaming:` block and use a new directory. The complete physical ensemble and evaluated subset then have separate physical denominators.

To compare scientific formulations, retain the original inventories and use a separate evaluation configuration with the PLET/RUSLE formulation YAML (see the [fixed-inventory guide](../../docs/bundled_models/independent_inventory.md)). The original inventories and the compatible scientific landscape must remain unchanged. For physical GIS outputs and preparation details, see the [GIS workflow](../../docs/gis_workflow.md).

## Native coupled execution and alternative AFO method

The four `formulation.yaml` files are also native coupled configurations. Their placement weights, limits and execution settings apply only to coupled runs; independent strategies instead use the study or optional strategy YAML. Feedlot practice codes are declared in the evaluation as an explicit source-targeting safeguard and must agree with the formulation. Native feedback-dependent placement is a separate workflow, not a decomposition of the independent study commands. See [advanced commands](../../docs/advanced_commands.md) for native invocation. The PLET/RUSLE concentration-increment method remains available using `plet_rusle/reference/afo_concentration.gpkg`; follow the [method-specific configuration instructions](../../docs/bundled_models/animal_feeding_operations.md#repeatable-demonstration). There are no separate legacy AFO model configurations or semi-stochastic duplicate scientific input sets.

## Fixed-inventory water-quality integration smoke tests

With the development and native extras installed, run `python -m pytest scripts/test_water_quality_integration.py` to evaluate identical field BMP inventories in the two bundled models and identical feedlot BMP inventories in both mass-based model formulations and the alternate PLET concentration-increment method. The checks use the complete hydrologic domain and its clipped metric parcel areas, with 20 field BMP implementations or two feedlot implementations per inventory. The full tutorial test also checks streaming and decoupled results and the summary-only strategy comparison. They are separate from the ordinary tests and are not calibrated predictions. For your own independent runs, follow the [AFO fixed-inventory guide](../../docs/bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices), including explicit source-targeting declarations and cost limitations.
