# Tutorial: generate, evaluate and investigate uncertainty

[Project overview](../../readme.md) | [Documentation](../../docs/index.md)

This tutorial illustrates generalizability beyond the original water-quality application; see [water-quality inventory evaluation](../../docs/bundled_models/independent_inventory.md) for the bundled annual models. This small synthetic landscape has two parcels with different eligibility, selection weights and areas. It demonstrates a custom practice code (`8001`) using a grassed physical design, stochastic placement/design and optional implementation costs. All inputs are illustrative. The recharge evaluator is a toy, not a validated hydrologic model.

From the repository root, install with `python -m pip install -e ".[reporting]"` and run:

```bash
basin-bmp-run examples/independent/study.yaml outputs/independent_study
basin-bmp-report outputs/independent_study
```

The study uses the crossed 144-evaluation experiment and summary-only retention. Inspect `outputs/independent_study/report/decision_report.json` and its `figures/`. Use `workflow: decoupled` and remove `streaming` for full inventory and scientific record retention. The [advanced commands guide](../../docs/advanced_commands.md#reuse-identical-inventories) demonstrates separate deterministic and stochastic evaluations of the same inventories.

## 1. Implementation variability

[strategy.yaml](strategy.yaml) generates 12 physical inventories, each with up to two BMPs. Field A supports two practices; Field B supports one. Costs are sampled separately from placement/design. No budget cap is imposed, so cost sampling does not change which BMPs are accepted. With decoupled retention, inspect `runs/illustrative_strategy/inventories/inventory_1.json` to see each individual placement's host, practice, design, treated parcels and realized cost. Each manifest records a content hash for every inventory.

## 2. Deterministic scientific evaluation

[evaluation.yaml](evaluation.yaml) evaluates all 12 inventories with the same deterministic scientific function (`increment_sd_mm: 0`). The illustrative response multiplies the maximum treated fraction per parcel by its area, then estimates a recharge increment. The maximum is a proxy, not a geometric union. Baseline and scenario values use identical baseline assumptions. Differences across outcomes arise from the physical inventories; cost has no role in the scientific function.

When separately evaluating the deterministic configuration (see the advanced guide), inspect its `summary.json` for scenario and baseline recharge volume, signed change, treated-area proxies and the fraction attaining the illustrative recharge target. The deterministic calculation should not be interpreted as a physical prediction.

## 3. Crossed and nested scientific uncertainty

[experiment.yaml](experiment.yaml) uses the exact same physical inventories. Three independently sampled epistemic mean-increment parameter sets each evaluate all 12 inventories, with four repetitions within each combination. The 144 evaluations include conditional variation represented by a nonnegative clamped normal response increment. `run_manifest.json` records sampled parameters; `summary.json` reports the descriptive finite-grid variance partition and target fractions conditional on parameter sets. Costs and BMP counts are counted once per inventory.

Classifying the mean increment as epistemic and conditional repetitions as aleatory is an illustrative scientific interpretation. In a real study justify those assumptions, distributions and scopes with evidence. Read [uncertainty experiments](../../docs/uncertainty_experiments.md) for limitations of the decomposition.

## 4. Analyze implementation and outcomes

The study generates `analysis.yaml` automatically and reads the crossed experiment summaries or retained inventories, reports occurrence frequencies, joint budget/recharge attainment and cost per positive recharge increment. It does not rerun any scientific calculations. A separate advanced example [analysis.yaml](analysis.yaml) targets the lower-level decoupled tutorial outputs. The budget and target are illustrative; this is not a recommendation or economic valuation of recharge. For multiple strategies, use the [strategy analysis guide](../../docs/ensemble_analysis.md).

## 5. Adapt to your own study

Replace the synthetic parcel attributes with your own landscape identifiers, dimensions and eligibility. Preserve the source GIS layer and identifier mapping. Select suitable practice design families and document weights and constraints. Replace the demonstration factory with an importable evaluator of your choice and declare the environmental metrics and model assets. Keep inventories fixed for structural comparisons, and use separate evaluation output directories. See [generation](../../docs/standalone_generation.md), [evaluation](../../docs/inventory_evaluation.md), and [ensemble interpretation](../../docs/ensemble_analysis.md).

See [study execution](../../docs/study_execution.md) for the study schema, streaming settings and decoupled alternative.
