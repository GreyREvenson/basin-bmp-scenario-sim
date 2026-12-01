"""Opt-in smoke tests using distributed East Fork scientific input files.

These intentionally use the real parcel domain and illustrative scientific
inputs, so they do not belong to the ordinary synthetic regression suite.
Run from the repository root with the native and development extras installed:
    python -m pytest scripts/test_water_quality_integration.py
"""
from pathlib import Path
import logging
import math

import numpy as np
import pytest

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.loading import load_and_validate_all
from basin_bmp_sim.config.settings import normalize_config, resolve_config_paths
from basin_bmp_sim.config.spatial_loading import _load_domain, _load_parcels
from basin_bmp_sim.config.validation.configuration import validate_config
from basin_bmp_sim.interfaces.annual_inventory_evaluator import evaluate_annual_inventory
from basin_bmp_sim.scenarios.standalone import StandaloneStrategy
from basin_bmp_sim.science.prepared_inputs import PreparedModelInputs

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'examples/east_fork/inputs/config'
LOGGER = logging.getLogger(__name__)

CASES = [
    ('east_fork_ex1dot1_lit_based_load_gen_lit_based_bmp_eff.yaml', False),
    ('east_fork_ex2dot1_plet_based_load_gen_plet_based_bmp_eff.yaml', False),
    ('east_fork_afo_mass_statistical_demo.yaml', True),
    ('east_fork_afo_mass_demo.yaml', True),
    ('east_fork_afo_demo.yaml', True),
]


def _config(name):
    path = CONFIG / name
    cfg = normalize_config(read_config(path))
    resolve_config_paths(cfg, path)
    validate_config(cfg)
    return cfg


@pytest.fixture(scope='module')
def inventories(tmp_path_factory):
    # Use one common clipped landscape, in the native domain's metric CRS,
    # so each group evaluates exactly the same physical inventory.
    cfg = _config(CASES[0][0])
    parcels = _load_parcels(cfg, _load_domain(cfg, LOGGER), LOGGER)
    by_pid = {str(row.pid): row for row in parcels.itertuples()}
    from basin_bmp_sim.execution.generate_inventory import generate_inventories
    import json
    root = tmp_path_factory.mktemp('physical_inventories')
    generate_inventories(ROOT / 'examples/east_fork/standalone_strategy.yaml', root)
    result = {False: json.loads((root / 'inventory_1.json').read_text(encoding='utf-8'))}
    for afo, cps in [(True, 313)]:
        result[afo] = StandaloneStrategy({
            'schema_version': 1, 'base_seed': 42, 'n_realizations': 1,
            'max_placements': 2, 'deterministic_design': True,
            'practices': [{'cps': cps, 'weight': 1}],
            'parcels': [{'pid': pid, 'area_ha': float(by_pid[pid].area_ha),
                         'perim_m': float(by_pid[pid].perim_m), 'weight': 1,
                         'eligible_cps': [cps]} for pid in ('1', '3')],
        }).generate(1, 42)
    return result


@pytest.mark.parametrize('name,afo', CASES, ids=[name.removesuffix('.yaml') for name, _ in CASES])
def test_fixed_inventory_on_full_watershed(name, afo, inventories):
    cfg = _config(name)
    shared = PreparedModelInputs(cfg, load_and_validate_all(cfg, LOGGER), LOGGER)._shared_payload()
    assert len(shared['parcel_ids']) > 1000
    inventory = inventories[afo]
    assert inventory['bmp_count'] == (2 if afo else 20)
    result = evaluate_annual_inventory(
        cfg, shared, inventory, np.random.default_rng(1234), LOGGER,
        feedlot_practice_codes=[313] if afo else [],
    )
    assert set(result) == {f'{p}_export' for p in shared['pollutants']}
    for locations in result.values():
        assert set(locations) == set(map(str, shared['outlet_oids']))
        for row in locations.values():
            assert all(math.isfinite(v) and v >= 0 for v in row.values())
    assert any(row['baseline'] > 0 for locations in result.values() for row in locations.values())
