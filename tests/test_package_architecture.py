"""Check the clean, canonical project layout and import boundaries."""

from __future__ import annotations

import ast
from importlib import resources
from pathlib import Path

import basin_bmp_sim
from basin_bmp_sim.verification.release_gate import audit_reference_evaluator


def test_source_tree_has_single_package_and_no_legacy_alias_files():
    """Verify source tree has single package and no legacy alias files."""
    root = Path(__file__).resolve().parents[1]
    source = root / "src"
    package = source / "basin_bmp_sim"
    assert package.is_dir()
    assert (source / "reference_backend").is_dir()
    # Ignore bytecode-only remnants, but reject actual legacy Python packages.
    assert {p.name for p in source.iterdir() if p.is_dir()
            and any(p.rglob("*.py"))} == {"basin_bmp_sim", "reference_backend"}
    assert {p.name for p in source.iterdir() if p.is_file() and p.suffix == ".py"} == set()
    assert not (root / "basin-bmp-sim").exists()
    assert not (package / "model.py").exists()
    assert not (package / "bmp.py").exists()
    assert not (package / "plotting.py").exists()
    assert not (package / "summaries.py").exists()
    for relative in (
        "common/landscape_geometry.py", "domain/parcel.py",
        "execution/output_safety.py",
        "common/utils.py", "domain/parameter_validation.py",
        "domain/statistics_validation.py", "domain/cost_tables.py",
        "analysis/inventory_decisions.py", "analysis/inventory_summary.py", "analysis/response_grids.py",
        "analysis/trajectories.py", "analysis/uncertainty_experiment.py",
        "domain/constants.py", "config/schema.py", "science/afo/inputs.py", "science/afo/shared.py",
        "science/afo/allocation.py", "science/afo/manure.py", "science/afo/recovery.py",
        "science/accounting/afo_accounting.py",
        "science/process_method_registry.py", "science/hydrology/runoff_plet_curve_number.py",
        "science/hydrology/infiltration_plet_balance.py", "science/sediment/soil_loss_rusle.py",
    ):
        assert not (package / relative).exists(), relative
    # Internal package migrations must not leave competing Python owners.
    # Bytecode remnants from an editable installation are harmless.
    for relative in ("scenarios", "results", "science/assemblies", "reporting", "certification",
                     "interfaces", "implementation", "bmp", "config/validation"):
        assert not any((package / relative).rglob("*.py")), relative
    assert not (package / "interfaces" / "bmi" / "public_contract_v1.json").exists()


def test_internal_python_imports_use_canonical_package_name():
    """Verify internal python imports use canonical package name."""
    package = Path(basin_bmp_sim.__file__).parent
    retired = (
        "basin_bmp_sim.common.landscape_geometry", "basin_bmp_sim.domain.parcel",
        "basin_bmp_sim.execution.output_safety",
        "basin_bmp_sim.common.utils", "basin_bmp_sim.domain.parameter_validation",
        "basin_bmp_sim.domain.statistics_validation", "basin_bmp_sim.domain.cost_tables",
        "basin_bmp_sim.analysis.inventory_decisions", "basin_bmp_sim.analysis.inventory_summary",
        "basin_bmp_sim.analysis.response_grids", "basin_bmp_sim.analysis.trajectories",
        "basin_bmp_sim.analysis.uncertainty_experiment",
        "src", "basin_bmp_sim.scenarios", "basin_bmp_sim.results",
        "basin_bmp_sim.domain.constants", "basin_bmp_sim.bmp",
        "basin_bmp_sim.config.schema", "basin_bmp_sim.config.validation",
        "basin_bmp_sim.config.settings", "basin_bmp_sim.config.reporting",
        "basin_bmp_sim.science.assemblies", "basin_bmp_sim.science.afo.inputs",
        "basin_bmp_sim.science.afo.shared", "basin_bmp_sim.science.afo.allocation",
        "basin_bmp_sim.science.afo.manure", "basin_bmp_sim.science.afo.recovery",
        "basin_bmp_sim.science.accounting.afo_accounting",
        "basin_bmp_sim.science.process_method_registry",
        "basin_bmp_sim.science.hydrology.runoff_plet_curve_number",
        "basin_bmp_sim.science.hydrology.infiltration_plet_balance",
        "basin_bmp_sim.science.sediment.soil_loss_rusle",
        "basin_bmp_sim.science.formulations.formulation_registry",
        "basin_bmp_sim.science.formulations.formulation_builder",
        "basin_bmp_sim.reporting", "basin_bmp_sim.certification",
        "basin_bmp_sim.interfaces", "basin_bmp_sim.implementation",
        "basin_bmp_sim.execution.ensemble_runner",
        "basin_bmp_sim.execution.ensemble_checkpoints",
        "basin_bmp_sim.execution.backend_selection",
        "basin_bmp_sim.execution.bmi_coupling",
    )
    for file in package.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                modules = [node.module, *(f"{node.module}.{alias.name}" for alias in node.names)]
            else:
                continue
            assert not any(module == prefix or module.startswith(prefix + ".")
                           for module in modules for prefix in retired), file


def test_numerical_analysis_is_separate_from_figure_rendering():
    """Keep numerical analysis usable independently of graphical presentation."""
    analysis = Path(basin_bmp_sim.__file__).parent / "analysis"
    for file in analysis.rglob("*.py"):
        if file.is_relative_to(analysis / "reporting"):
            continue
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                assert not node.name.startswith("render_"), file
            elif isinstance(node, ast.Import):
                assert not any(alias.name.split(".")[0] == "matplotlib"
                               for alias in node.names), file
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] != "matplotlib", file


def test_packaged_scientific_asset_and_reference_evaluator_are_accessible():
    """Verify packaged scientific asset and reference evaluator are accessible."""
    root = resources.files("basin_bmp_sim")
    table = root.joinpath("data", "afo", "manure_excretion_reference.csv")
    assert table.is_file() and table.read_text(encoding="utf-8").startswith("species,")
    assert audit_reference_evaluator()["passed"]


def test_completed_outputs_and_analysis_do_not_import_execution():
    """Reporting completed runs must not load or own a simulation runner."""
    package = Path(basin_bmp_sim.__file__).parent
    for owner in ("outputs", "analysis"):
        for file in (package / owner).rglob("*.py"):
            tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                else:
                    continue
                assert not any(name == "basin_bmp_sim.execution" or
                               name.startswith("basin_bmp_sim.execution.")
                               for name in names), file
