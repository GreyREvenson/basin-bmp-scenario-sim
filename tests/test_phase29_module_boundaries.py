"""Verify canonical owners for configuration, placement and annual science."""

from __future__ import annotations

import ast
from importlib import import_module
from pathlib import Path


_PACKAGE = Path(__file__).resolve().parents[1] / "src" / "basin_bmp_sim"


def test_removed_monoliths_have_no_compatibility_stubs() -> None:
    assert not (_PACKAGE / "config" / "validation.py").exists()
    assert not (_PACKAGE / "science" / "plet_rusle.py").exists()
    # An in-place upgrade can leave ignored bytecode after Git removes the source.
    retired = _PACKAGE / "implementation"
    remaining = sorted(
        path.relative_to(retired)
        for path in retired.rglob("*")
        if (path.is_file() or path.is_symlink())
        and not (path.parent.name == "__pycache__" and path.suffix == ".pyc")
    )
    assert not remaining, f"Unexpected files in the retired implementation package: {remaining}"
    assert not (_PACKAGE / "science" / "model_context.py").exists()
    assert not (_PACKAGE / "science" / "prepared_inputs.py").exists()
    assert not (_PACKAGE / "science" / "formulations" / "annual_realization.py").exists()

    # Validate canonical imports rather than relying on old re-export modules.
    names = (
        "domain.parameter_validation",
        "domain.statistics_validation",
        "config.validation.configuration",
        "config.validation.plet",
        "config.validation.selection",
        "config.validation.statistical",
        "config.table_sources",
        "config.plet_loading",
        "config.strategy",
        "config.parcel_source",
        "bmp_generation.strategy",
        "bmp_generation.designs",
        "bmp_generation.selection",
        "domain.placement",
        "science.annual.context",
        "science.annual.inputs",
        "science.annual.realization",
        "science.bmp_response.records",
        "science.bmp_response.sampling",
        "outputs.annual_replay",
        "science.plet_state",
        "science.plet_classification",
        "science.plet_sampling",
        "science.plet_initialization",
    )
    for name in names:
        import_module("basin_bmp_sim." + name)


def test_scientific_classification_does_not_import_input_loaders() -> None:
    source = (_PACKAGE / "science" / "plet_classification.py").read_text(encoding="utf-8")
    parsed = ast.parse(source)
    imports = [node.module for node in ast.walk(parsed) if isinstance(node, ast.ImportFrom)]
    assert all(not (name or "").startswith("basin_bmp_sim.config") for name in imports)


def test_code_imports_only_canonical_plet_and_validation_modules() -> None:
    removed = {
        "basin_bmp_sim.config.validation",
        "basin_bmp_sim.science.plet_rusle",
        "basin_bmp_sim.science.model_context",
        "basin_bmp_sim.science.prepared_inputs",
        "basin_bmp_sim.science.formulations.annual_realization",
    }
    for source_path in _PACKAGE.rglob("*.py"):
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert node.module not in removed, (source_path, node.lineno)
                assert not (node.module or "").startswith("basin_bmp_sim.implementation"), (source_path, node.lineno)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name not in removed, (source_path, node.lineno)
                    assert not alias.name.startswith("basin_bmp_sim.implementation"), (source_path, node.lineno)
