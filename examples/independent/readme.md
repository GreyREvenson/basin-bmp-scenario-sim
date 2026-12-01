# Tutorial: generate, evaluate and investigate uncertainty

[Project overview](../../readme.md) | [Documentation](../../docs/index.md)

This tutorial illustrates generalizability beyond the original water-quality application; see [water-quality inventory evaluation](../../docs/bundled_models/independent_inventory.md) for the bundled annual models. This small synthetic landscape has two parcels with different eligibility, selection weights and areas. It demonstrates a custom practice code (`8001`) using a grassed physical design, stochastic placement/design and optional implementation costs. All inputs are illustrative. The recharge evaluator is a toy, not a validated hydrologic model.

From the repository root, install with `python -m pip install -e .` and run:

```bash
basin-bmp-generate examples/independent/strategy.yaml outputs/inventories
basin-bmp-evaluate examples/independent/evaluation.yaml outputs/inventories outputs/evaluation
basin-bmp-evaluate examples/independent/experiment.yaml outputs/inventories outputs/experiment
basin-bmp-analyze examples/independent/analysis.yaml outputs/decision_report.json
```

The same commands can be invoked as `python -m basin_bmp_sim.execution.generate_inventory` and `python -m basin_bmp_sim.execution.evaluate_inventory` with the respective arguments. Choose new output directories when repeating the tutorial.

## 1. Implementation variability

[strategy.yaml](strategy.yaml) generates 12 physical inventories, each with up to two BMPs. Field A supports two practices; Field B supports one. Costs are sampled separately from placement/design. No budget cap is imposed, so cost sampling does not change which BMPs are accepted. Inspect `inventory_1.json` to see each individual placement's host, practice, design, treated parcels and realized cost. Each manifest records a content hash for every inventory.

## 2. Deterministic scientific evaluation

[evaluation.yaml](evaluation.yaml) evaluates all 12 inventories with the same deterministic scientific function (`increment_sd_mm: 0`). The illustrative response multiplies the maximum treated fraction per parcel by its area, then estimates a recharge increment. The maximum is a proxy, not a geometric union. Baseline and scenario values use identical baseline assumptions. Differences across outcomes arise from the physical inventories; cost has no role in the scientific function.

Inspect `outputs/evaluation/summary.json` for scenario and baseline recharge volume, signed change, treated-area proxies and the fraction attaining the illustrative recharge target. The deterministic calculation should not be interpreted as a physical prediction.

## 3. Crossed and nested scientific uncertainty

[experiment.yaml](experiment.yaml) uses the exact same physical inventories. Three independently sampled epistemic mean-increment parameter sets each evaluate all 12 inventories, with four repetitions within each combination. The 144 evaluations include conditional variation represented by a nonnegative clamped normal response increment. `run_manifest.json` records sampled parameters; `summary.json` reports the descriptive finite-grid variance partition and target fractions conditional on parameter sets. Costs and BMP counts are counted once per inventory.

Classifying the mean increment as epistemic and conditional repetitions as aleatory is an illustrative scientific interpretation. In a real study justify those assumptions, distributions and scopes with evidence. Read [uncertainty experiments](../../docs/uncertainty_experiments.md) for limitations of the decomposition.

## 4. Analyze implementation and outcomes

[analysis.yaml](analysis.yaml) reads the crossed experiment and its physical inventories, reports occurrence frequencies, joint budget/recharge attainment and cost per positive recharge increment. It does not rerun any scientific calculations. Its paths resolve relative to the configuration file and assume the commands above were run from the repository root. The budget and target are illustrative; this is not a recommendation or economic valuation of recharge. For multiple strategies, use the [strategy analysis guide](../../docs/ensemble_analysis.md).

## 5. Adapt to your own study

Replace the synthetic parcel attributes with your own landscape identifiers, dimensions and eligibility. Preserve the source GIS layer and identifier mapping. Select suitable practice design families and document weights and constraints. Replace the demonstration factory with an importable evaluator of your choice and declare the environmental metrics and model assets. Keep inventories fixed for structural comparisons, and use separate evaluation output directories. See [generation](../../docs/standalone_generation.md), [evaluation](../../docs/inventory_evaluation.md), and [ensemble interpretation](../../docs/ensemble_analysis.md).

## Streaming experiment

Run the same 144-evaluation experiment with summary-only retention:

```bash
basin-bmp-stream examples/independent/strategy.yaml examples/independent/experiment.yaml outputs/stream --retention summary --workers 2 --batch-size 4 --quantile-sample-size 64
```

See the [streaming guide](../../docs/streaming_execution.md) for options and recovery.
