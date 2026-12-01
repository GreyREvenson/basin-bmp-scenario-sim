# Graphical reporting for independent BMP experiments

The coupled native workflow continues to produce its original cumulative BMP count/cost versus pollutant reduction plots. Independent and streaming workflows use the same model-agnostic decision report for graphics. They do not require a particular watershed model or BMI implementation.

Install the optional plotting dependency with `python -m pip install -e ".[reporting]"` (the native extra already includes matplotlib). Run `basin-bmp-analyze` first, then:

```bash
basin-bmp-plot outputs/decision_report.json outputs/figures
```

Alternatively, `python -m basin_bmp_sim.execution.plot_inventory` accepts the same arguments. The output directory must be new. SVGs are indexed in `plot_index.json`, which records their meaning, applicable metric/target and the source report hash. Use `--kind` repeatedly to select plot families, and `--metric` and `--location` to restrict the plotted supports. Example:

```bash
basin-bmp-plot outputs/decision_report.json outputs/tn_figures --metric TN_export --location 1 --kind trajectory --kind budget --kind distribution --kind variance
```

| Plot family | Information and requirements |
|---|---|
| `trajectory` | Signed cumulative change vs BMP count and known cumulative cost, for explicitly requested attributed paths |
| `budget` | Empirical attainment at the last affordable prefix for each predefined budget and target; strategies with matching target definitions appear together |
| `distribution` | Scenario, baseline and paired change histograms, with specified target thresholds where applicable; exact bins for decoupled records, exact or reservoir-based bins for streaming |
| `variance` | Four descriptive finite-ensemble crossed variance components for balanced experiments; not causal sensitivity indices |
| `conditional` | Target attainment by sampled parameter set |
| `tradeoff` | Mean cost vs empirical attainment; mean cost vs each configured objective, marking nondominated strategies in the full objective space |
| `effectiveness` | Mean cost per beneficial unit, conditional on known cost and strictly favorable change; included evaluation counts are recorded |

Available graphs are generated; missing information is not inferred. In particular, a summary-only streaming experiment must enable `--quantile-sample-size` to include distributions. The histogram reports its sample size and method; an approximate histogram is not an exact target probability. Target attainment uses all evaluations, not the reservoir. Graphs describe empirical ensemble outcomes, not independence-based confidence intervals or independently validated forecasts. No geographic aggregation is inferred. Existing GIS frequency tables can be joined to the source parcel or feature data in a GIS.

## Attributed cumulative implementation-response trajectories

If a scientific model provides per-BMP environmental impact estimates that reconcile with the overall paired modeled change, the framework can accumulate those signed impacts and costs along an assumed implementation sequence without executing the scientific model again. The default is the inventory generation order. It is an arbitrary ordering for presentation unless it reflects a specified implementation sequence. Scientific effects themselves can depend on the order and interactions among practices. Contributions may be positive or negative, and a cumulative curve need not be monotonic. Water-quality load reductions have negative scenario-minus-baseline change; other metrics may have a different preferred direction.

Intermediate points are **attributed prefix changes**, not necessarily independently simulated responses to partial inventories. For example, an upstream BMP can change the load available for treatment by a downstream wetland. A model that attributes contributions using the completed inventory may allocate interaction effects differently from a separate simulation of a partial inventory. The bundled annual evaluator attributes each actual signed delivered-load change as it completes the existing scientific placement accounting, including induced manure-receiving-field changes. The illustrative recharge evaluator accounts for overlapping treatments in sequence.

Users may alternatively execute their model on successive valid subsets of the physical inventory (even after adding each BMP), under appropriately matched scientific forcing and parameters. For a complex watershed model or large ensemble, these repeated full-model evaluations may be computationally expensive. This reporting workflow does not automatically orchestrate subset simulations or claim equivalence to them. A physical subset must have consistent IDs, counts, cost and design fields, and retain the appropriate landscape identity. Any model-specific interactions or path dependence must be considered.

## Enable optional attribution and bounded reporting

In an evaluation YAML file, add:

```yaml
trajectory:
  budgets_usd: [0, 5000, 10000, 20000]
  sample_size: 20
```

`budgets_usd` is optional, must be strictly increasing and nonnegative, and requires configured targets on paired `change` or `scenario` quantities. `sample_size` is optional (default 20, 0–1000); it retains the lexicographically earliest evaluation IDs for trajectory plotting, not a random or representative sample. A value of zero disables retention of individual paths while retaining budget attainment counters. The same configuration works with both decoupled and streaming execution; it is not necessary to retain all individual outputs to produce these graphs. Summary-only mode keeps bounded path samples and budget counters, not all individual attributed impacts. Compact mode retains the selected scalar responses but not individual BMP impacts; detailed mode and explicitly retained IDs retain those impacts. In decoupled evaluation each attributed record is stored alongside its paired metric values.

At each budget, the last affordable prefix is selected; this does not skip an unaffordable practice to search for cheaper practices later in the sequence. The zero-BMP baseline is available before any placement, and zero-cost placements are included if affordable in the prefix. The final affordable point uses the actual paired modeled outcome when all practices fit. Unknown costs produce conservative lower and upper bounds for attainment; they are never treated as zero. These budget curves are not optimization or estimates from independently regenerated budget-specific strategies. To assess actual performance of distinct budget-constrained implementation strategies, generate and evaluate them separately, then compare their results. A budget curve can decline if later practices have unfavorable attributed changes.

## Optional model attribution contract

An evaluator remains a callable `(inventory, rng) -> metric values`. A factory may additionally expose an `evaluate_with_impacts(inventory, rng)` callable attribute. It returns `(metric_values, impacts)`, where `impacts` is an ordered list with one entry per placement:

```python
{
    "placement_id": 1,
    "changes": {"TN_export": {"1": -12.5}, "TP_export": {"1": -0.8}}
}
```

This example assumes exactly two paired metrics at outlet `1`; include all paired metrics and their declared locations. Unpaired metrics do not have a change attribution contract. Values are signed scenario-minus-baseline in canonical metric units, finite, and must sum to the overall paired change within a numerical tolerance for cancellation. The evaluator is responsible for a scientifically meaningful attribution rule; validation of reconciliation does not establish a unique or causal allocation. The attributed and ordinary call should use identical scientific assumptions and RNG policy. The framework rejects unsupported attribution requests or inconsistent contributions, rather than silently substituting an approximation. Models without individual impact attribution still support the other applicable graphs.
