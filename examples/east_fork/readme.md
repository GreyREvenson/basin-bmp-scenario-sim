# East Fork example inputs

[Main README](../../readme.md) | [Configuration](../../docs/bundled_models/configuration.md)

All commands below are run from the repository root after `python -m pip install -e ".[native]"`.
The example configurations are under `examples/east_fork/inputs/config/`.
They resolve their input paths relative to their own YAML file. Use an empty or
new directory for every run; `--outputs` is resolved from the working directory.

For independent generation and evaluation of identical water-quality BMP inventories with the statistical and PLET/RUSLE formulations, see the [fixed-inventory evaluation guide](../../docs/bundled_models/independent_inventory.md). The configurations below also support the coupled native workflow.


## Generate physical BMP inventories without a scientific model

With GIS dependencies installed, run from the repository root:

```console
basin-bmp-generate examples/east_fork/standalone_strategy.yaml outputs/east_fork_inventory --gis-tables
```

This uses the existing parcel GeoPackage, geometry, selection weights and drainage links to generate 12 illustrative inventories (up to 20 BMPs each), without initializing a pollutant model. Eligibility for cover crops is assumed across the domain for demonstration, not inferred from land use. See the [GIS workflow](../../docs/gis_workflow.md) for practical eligibility tables, geometry requirements and GIS join instructions.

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

With the development and native extras installed, run `python -m pytest scripts/test_water_quality_integration.py` to evaluate identical field BMP inventories in the two bundled models and identical feedlot BMP inventories in all three AFO configurations. The checks use the complete hydrologic domain and its clipped metric parcel areas, but only two BMP implementations per inventory. They are separate from the ordinary tests and are not calibrated predictions. For your own independent runs, follow the [AFO fixed-inventory guide](../../docs/bundled_models/independent_inventory.md#animal-feeding-operations-and-feedlot-practices), including explicit source-targeting declarations and cost limitations.
