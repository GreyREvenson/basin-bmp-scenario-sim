# East Fork example inputs

[Main README](../../readme.md) | [Configuration](../../docs/bundled_models/configuration.md)

All commands below are run from the repository root after `python -m pip install -e ".[native]"`.
The example configurations are under `examples/east_fork/inputs/config/`.
They resolve their input paths relative to their own YAML file. Use an empty or
new directory for every run; `--outputs` is resolved from the working directory.

For independent generation and evaluation of identical water-quality BMP inventories with the statistical and PLET/RUSLE formulations, see the [fixed-inventory evaluation guide](../../docs/bundled_models/independent_inventory.md). The configurations below also support the coupled native workflow.


## Uncertainty-informed water-quality planning tutorial

This end-to-end example illustrates how a stakeholder could investigate the likelihood of meeting an annual nitrogen-load reduction objective within an implementation budget under uncertainty. The landscape contains real East Fork parcel geometry, but the scientific coefficients, selection rules, costs, failure probabilities and targets are illustrative. Do not interpret its numerical results as a calibrated watershed assessment or an actual adoption forecast.

From the repository root, use new output directories:

```bash
basin-bmp-generate examples/east_fork/standalone_strategy.yaml outputs/east_fork_inventory --gis-tables
basin-bmp-evaluate examples/east_fork/evaluation.yaml outputs/east_fork_inventory outputs/east_fork_evaluation
basin-bmp-analyze examples/east_fork/analysis.yaml outputs/east_fork_decisions.json
basin-bmp-plot outputs/east_fork_decisions.json outputs/east_fork_figures --metric TN_export
```

1. The strategy reads the full clipped parcel domain, physical dimensions, selection weights and downstream links. It generates 12 inventories with up to 20 cover crop implementations each. Explicit uniform practice eligibility is a demonstration assumption, not an inference from land use. Use a parcel-specific eligibility table for real planning studies.
2. The evaluator uses the bundled statistical annual load formulation and paired modeled outlet predictions at outlet `1` (TN, TP and TSS in kg/yr). The same physical inventories are reused for two sampled failure-probability parameter sets and two conditional scientific repetitions. To keep the tutorial small, only inventory IDs 1–3 are evaluated: 3 × 2 × 2 = 12 evaluations. Remove `inventory_ids` and increase the experimental counts for substantive experiments.
3. The decision report assesses an illustrative reduction in annual TN export of at least 100 kg/yr (`change <= -100`), a $20,000 implementation budget, their joint attainment, and cost per beneficial TN reduction. The target is relative to a paired modeled baseline, not an absolute regulatory load cap. To assess a specified absolute load target instead, use `quantity: scenario` and the appropriate threshold. The full generated ensemble and evaluated subset have distinct physical denominators.

Read `run_manifest.json` for provenance and completion. The analysis report includes conditional target attainment by parameter set as well as pooled attainment. Failure-probability uncertainty is treated as epistemic for this experiment; individual failure events conditional on that probability are treated as aleatory. The placement distribution is conditional on the assumed strategy. The small sample sizes demonstrate software behavior, not reliable estimates of real-world probabilities or formal confidence intervals. See [uncertainty experiments](../../docs/uncertainty_experiments.md) for interpretation.

### Streaming and comparing management strategies

To investigate the same outcome without saving each inventory or evaluation, run:

```bash
basin-bmp-stream examples/east_fork/standalone_strategy.yaml examples/east_fork/evaluation.yaml outputs/east_fork_stream --retention summary --budget-usd 20000 --cost-effectiveness TN_export 1 decrease --quantile-sample-size 64
basin-bmp-stream examples/east_fork/standalone_strategy_limited.yaml examples/east_fork/evaluation.yaml outputs/east_fork_stream_limited --retention summary --budget-usd 20000 --cost-effectiveness TN_export 1 decrease --quantile-sample-size 64
basin-bmp-analyze examples/east_fork/stream_analysis.yaml outputs/east_fork_stream_comparison.json
basin-bmp-plot outputs/east_fork_stream_comparison.json outputs/east_fork_stream_figures --metric TN_export
```

The second strategy limits implementation to 10 BMPs. The evaluation assumptions, selected IDs and seed policies are the same. This enables a descriptive comparison of implementation costs, nitrogen and phosphorus outcomes, joint target/budget attainment, and nondominated mean cost/environmental trade-offs. Both streaming runs retain no individual records by default. The comparison uses their verified summaries, and the decision criteria must match those specified at simulation time. This is not optimization, a paired significance test, or a claim that the strategy with more BMPs is necessarily preferable. See [ensemble analysis](../../docs/ensemble_analysis.md) and [streaming execution](../../docs/streaming_execution.md).

To compare scientific formulations, retain the original inventories and use a separate evaluation configuration with the PLET/RUSLE model YAML and its scientific assets (see the [fixed-inventory guide](../../docs/bundled_models/independent_inventory.md)). The original inventories and the compatible scientific landscape must remain unchanged. For physical GIS outputs and preparation details, see the [GIS workflow](../../docs/gis_workflow.md).

## Native examples

```bash
basin-bmp-sim examples/east_fork/inputs/config/east_fork_ex1dot1_lit_based_load_gen_lit_based_bmp_eff.yaml --outputs outputs/east_fork_statistical
basin-bmp-sim examples/east_fork/inputs/config/east_fork_ex2dot1_plet_based_load_gen_plet_based_bmp_eff.yaml --outputs outputs/east_fork_plet
basin-bmp-sim examples/east_fork/inputs/config/east_fork_afo_mass_demo.yaml --outputs outputs/east_fork_afo_mass
```

| Configuration (filename in `inputs/config/`) | Purpose |
|---|---|
| `east_fork_ex1dot1_lit_based_load_gen_lit_based_bmp_eff.yaml` | Statistical, deterministic input values |
| `east_fork_ex1dot2_lit_based_load_gen_lit_based_bmp_eff.yaml` | Statistical, stochastic input values |
| `east_fork_ex2dot1_plet_based_load_gen_plet_based_bmp_eff.yaml` | PLET/RUSLE, deterministic inputs |
| `east_fork_ex2dot2_plet_based_load_gen_plet_based_bmp_eff.yaml` | PLET/RUSLE, semi-stochastic |
| `east_fork_ex2dot3_plet_based_load_gen_plet_based_bmp_eff.yaml` | PLET/RUSLE, stochastic |
| `east_fork_afo_demo.yaml` | PLET concentration-increment AFO |
| `east_fork_afo_mass_demo.yaml` | PLET mass-based AFO |
| `east_fork_afo_mass_statistical_demo.yaml` | Statistical mass-based AFO |

Fixed inputs do not by themselves make placement deterministic. Inspect the
YAML stopping conditions, stochastic flags and costs before running. AFO
locations, animal inventories and manure coefficients are synthetic; see
[example metadata](../../docs/bundled_models/afo_example_metadata.md). The example input
files are not a calibrated East Fork assessment.

For a small native smoke run, the Python API allows overriding scenario count
and BMP count without editing the distributed configuration:

```python
from basin_bmp_sim.execution.cli import run_from_config
run_from_config(
    "examples/east_fork/inputs/config/east_fork_afo_mass_demo.yaml",
    outputs="outputs/east_fork_smoke", n_scenarios=1, bmp_limit_n=1,
    n_jobs=1, make_plots=False,
)
```

Check `run_manifest.json` for `complete` before using the outputs. Consult the
[input/output reference](../../docs/bundled_models/input_output_reference.md) for units and
file meanings. For selected-backend JSON ensembles, point the startup manifest
at one of these YAML files and follow the [backend guide](../../docs/bundled_models/backend_bmi.md).

## Fixed-inventory water-quality integration smoke tests

With the development and native extras installed, run `python -m pytest scripts/test_water_quality_integration.py` to evaluate identical field BMP inventories in the two bundled models and identical feedlot BMP inventories in all three AFO configurations. The checks use the complete hydrologic domain and its clipped metric parcel areas, with 20 field BMP implementations or two feedlot implementations per inventory. The full tutorial test also checks streaming and decoupled results and the summary-only strategy comparison. They are separate from the ordinary tests and are not calibrated predictions. For your own independent runs, follow the [AFO fixed-inventory guide](../../docs/bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices), including explicit source-targeting declarations and cost limitations.
