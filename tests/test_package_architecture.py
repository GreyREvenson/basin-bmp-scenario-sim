"""Check the clean, canonical project layout and import boundaries."""

from __future__ import annotations

import ast
from importlib import resources
from pathlib import Path

import basin_bmp_sim
from basin_bmp_sim.verification.release_gate import audit_public_reference_backend
from basin_bmp_sim.interfaces.bmi.public_contract import verify_public_contract


def test_source_tree_has_single_package_and_no_legacy_alias_files():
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
    # Internal package migrations must not leave competing Python owners.
    # Bytecode remnants from an editable installation are harmless.
    for relative in ("scenarios", "results", "science/assemblies", "reporting", "certification"):
        assert not any((package / relative).rglob("*.py")), relative


def test_internal_python_imports_use_canonical_package_name():
    package = Path(basin_bmp_sim.__file__).parent
    retired = (
        "src", "basin_bmp_sim.scenarios", "basin_bmp_sim.results",
        "basin_bmp_sim.science.assemblies",
        "basin_bmp_sim.science.formulations.formulation_registry",
        "basin_bmp_sim.science.formulations.formulation_builder",
        "basin_bmp_sim.reporting", "basin_bmp_sim.certification",
    )
    for file in package.rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module is not None:
                modules = [node.module]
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


def test_packaged_scientific_assets_and_public_contract_are_accessible():
    root = resources.files("basin_bmp_sim")
    table = root.joinpath("data", "afo", "manure_excretion_reference.csv")
    assert table.is_file() and table.read_text(encoding="utf-8").startswith("species,")
    verify_public_contract()
    assert audit_public_reference_backend()["passed"]
