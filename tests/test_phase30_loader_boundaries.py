"""Enforce the canonical input-loading ownership after the loader split."""

from __future__ import annotations

import ast
from importlib import import_module
from pathlib import Path
import subprocess
import sys


PACKAGE = Path(__file__).resolve().parents[1] / "src" / "basin_bmp_sim"


def test_loader_is_orchestrator_not_a_legacy_export_surface() -> None:
    """Verify loader is orchestrator not a legacy export surface."""
    loading = import_module("basin_bmp_sim.config.annual.inputs")
    tree = ast.parse(Path(loading.__file__).read_text(encoding="utf-8"))
    functions = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    assert functions == {"_load_pollutants", "_load_cps", "load_and_validate_all"}
    assert callable(loading.load_and_validate_all)
    for obsolete in (
        "load_bmp_selection_probabilities",
        "load_trajectory_records",
        "_load_bmp_cost",
        "_load_pollutant_load_rate",
        "_load_optional_outlet_stats",
    ):
        assert not hasattr(loading, obsolete)


def test_new_input_modules_own_their_implementations() -> None:
    """Verify new input modules own their implementations."""
    modules = {
        "config.annual.spatial": ("_load_domain", "_load_parcels", "_build_parcel_down_map", "build_parcel_outlet_map"),
        "config.annual.delivery": ("load_outlet_statistics", "_load_delivery_ratios", "_complete_delivery_ratio_defaults"),
        "config.annual.tables": ("_read_gpkg_input_table", "_load_fixed_numeric_variable_table"),
        "config.annual.scopes": ("assign_parcels_to_hucs", "load_scoped_input_tables"),
        "config.annual.geopackage_schema": ("_validate_input_package_schema",),
        "config.annual.strategy": ("_load_parcel_selection", "_load_bmp_cost", "load_bmp_selection_probabilities"),
        "config.annual.bmp_response": ("_load_bmp_efficiency", "_complete_plet_bmp_efficiency_coverage"),
        "config.annual.plet_rusle": (
            "_load_plet_parameter_table", "_append_parameter_defaults",
            "_assemble_parcel_parameter_source", "_assemble_plet_hydrology_source",
            "_assemble_plet_concentration_source",
        ),
        "config.annual.statistical": ("_load_pollutant_load_rate", "_resolve_aggregate_pathway_fractions"),
        "outputs.annual_trajectories": ("load_trajectory_records",),
    }
    for path, functions in modules.items():
        module = import_module("basin_bmp_sim." + path)
        for name in functions:
            assert getattr(module, name).__module__ == module.__name__, (path, name)


def test_annual_selection_and_cost_tables_load_without_scientific_modules(tmp_path):
    """Verify annual selection and cost tables load without scientific modules.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    (tmp_path / "selection.csv").write_text("cps,probability\n340,1\n", encoding="utf-8")
    (tmp_path / "cost.csv").write_text("cps,unit,value\n340,USD/ha,50\n", encoding="utf-8")
    code = """
import sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
from basin_bmp_sim.config.annual.strategy import load_bmp_selection_probabilities, _load_bmp_cost
root = Path(sys.argv[2])
logger = SimpleNamespace(verbose=lambda *args: None, warning=lambda *args: None)
assert load_bmp_selection_probabilities(root / 'selection.csv', [340], logger).probability.tolist() == [1.0]
assert _load_bmp_cost({'bmp_cost': root / 'cost.csv'}, [340], logger).value.tolist() == [50.0]
assert 'basin_bmp_sim.science' not in sys.modules
assert 'basin_bmp_sim.config.annual.bmp_response' not in sys.modules
assert 'basin_bmp_sim.config.annual.inputs' not in sys.modules
"""
    subprocess.run([sys.executable, "-I", "-c", code, str(PACKAGE.parent), str(tmp_path)], check=True)


def test_lower_level_modules_do_not_import_input_orchestrator() -> None:
    """Verify lower level modules do not import input orchestrator."""
    paths = (
        PACKAGE / "config" / "annual" / "spatial.py",
        PACKAGE / "config" / "annual" / "delivery.py",
        PACKAGE / "config" / "annual" / "tables.py",
        PACKAGE / "config" / "annual" / "scopes.py",
        PACKAGE / "config" / "annual" / "bmp_response.py",
        PACKAGE / "config" / "annual" / "strategy.py",
        PACKAGE / "config" / "annual" / "plet_rusle.py",
        PACKAGE / "config" / "annual" / "statistical.py",
        PACKAGE / "outputs" / "annual_trajectories.py",
    )
    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module != "basin_bmp_sim.config.annual.inputs", path
                if node.module == "basin_bmp_sim.config.annual":
                    assert all(alias.name != "inputs" for alias in node.names), path
            elif isinstance(node, ast.Import):
                assert all(alias.name != "basin_bmp_sim.config.annual.inputs" for alias in node.names), path
