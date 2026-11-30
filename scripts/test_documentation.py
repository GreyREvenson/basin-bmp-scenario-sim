"""Opt-in release checks against the maintained guides and bundled examples.

Run from the repository root: python -m pytest scripts/test_documentation.py.
These checks intentionally depend on repository data, unlike ordinary tests.
"""
from pathlib import Path
import re

import pytest

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.settings import normalize_config, resolve_config_paths
from basin_bmp_sim.config.validation.configuration import validate_config

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXAMPLES = ROOT / "examples/east_fork/inputs/config"


def test_documentation_local_links_exist():
    paths = [ROOT / "readme.md", ROOT / "contributing.md",
             *DOCS.rglob("*.md"), *(ROOT / "examples").rglob("*.md")]
    missing = []
    for path in paths:
        for target in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8")):
            base = target.split("#", 1)[0]
            if not base or re.match(r"\w+://|mailto:", base):
                continue
            if not (path.parent / base).exists():
                missing.append(f"{path.relative_to(ROOT)}: {target}")
    assert not missing, "\n".join(missing)


def test_phase_notes_are_archived_and_labelled():
    assert not list(DOCS.glob("phase[0-9]*.md"))
    assert not list(DOCS.glob("architecture_refactor*.md"))
    archive = list((DOCS / "history").glob("phase[0-9]*.md"))
    assert archive
    for path in archive:
        assert "Historical development record" in path.read_text(encoding="utf-8")
    for path in [ROOT / "readme.md", *DOCS.glob("*.md")]:
        assert not re.search(r"\]\([^)]*history/phase\d+_", path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", sorted(EXAMPLES.glob("*.yaml")), ids=lambda p: p.stem)
def test_example_configuration_is_documented_and_valid(path):
    guide = (ROOT / "examples/east_fork/readme.md").read_text(encoding="utf-8")
    assert path.name in guide
    cfg = normalize_config(read_config(path))
    resolve_config_paths(cfg, path)
    validate_config(cfg)
    for key in ("domain", "parcels", "outlets", "huc_parameters", "bmp_efficiency",
                "bmp_cost", "animal_operations", "bmp_sel"):
        if cfg.get(key):
            assert Path(cfg[key]).is_file(), f"{path.name}: {key}"
