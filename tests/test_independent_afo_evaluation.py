"""Fixed physical inventories reuse native AFO source and recovery accounting."""
from copy import deepcopy
import logging

import numpy as np
import pytest
from shapely.geometry import box

from basin_bmp_sim.science.annual.evaluator import evaluate_annual_inventory
from basin_bmp_sim.execution.annual.runner import _run_one_scenario
from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from annual_input_fixtures import native_inputs, science_inputs
from test_plet_end_to_end_regression import _config, _single_mass_afo_payload

LOGGER = logging.getLogger(__name__)


def _inventory(shared, host='P1', *, count=1):
    return BMPStrategy({
        'schema_version': 1, 'base_seed': 42, 'n_realizations': 1,
        'max_placements': count, 'deterministic_design': True,
        'practices': [{'cps': 340, 'weight': 1}],
        'parcels': [{'pid': pid, 'area_ha': float(shared['parcel_area_ha'][i]),
                     'perim_m': float(shared['parcel_perim_m'][i]), 'weight': 1,
                     'eligible_cps': [340] if pid == host else []}
                    for i, pid in enumerate(shared['parcel_ids'])],
    }).generate(1, 42)


def _payload(mode):
    shared = _single_mass_afo_payload(statistical=mode == 'statistical')
    if mode == 'concentration':
        afo = shared['afo_inputs']
        afo.update(method='concentration_increment', manure_concentration_increments=[
            {'land_cover': 'cropland', 'pollutant': pol, 'statistics': {'value': val}}
            for pol, val in [('TN', 3.), ('TP', .3)]])
    else:
        shared['afo_inputs']['management'][0]['collection_fraction'] = .5
        shared['afo_inputs']['feedlot_manure_effects'] = [
            {'afo_id': 'demo', 'cps': 340, 'additional_collection_fraction': .5}]
    return shared


@pytest.mark.parametrize('mode', ['concentration', 'plet_rusle', 'statistical'])
@pytest.mark.parametrize('feedlot', [True, False])
def test_fixed_afo_matches_coupled_delivered_reductions(mode, feedlot, tmp_path, monkeypatch):
    shared = _payload(mode)
    # Scientific equivalence requires identical realized scientific parameters,
    # not identical draws from intentionally different RNG policies.
    if mode != 'concentration':
        for stats in shared['afo_inputs']['excretion_factors'].values():
            for key, value in stats.items():
                if 'mean' in value:
                    stats[key] = {'value': value['mean']}
    if not feedlot:
        shared['feedlot_bmp_cps'] = set()
        shared['afo_inputs'].pop('feedlot_manure_effects', None)
    cfg = _config(tmp_path)
    inventory = _inventory(shared)
    snapshot = deepcopy(inventory)
    declaration = [340] if feedlot else []
    written = {}
    monkeypatch.setattr('basin_bmp_sim.execution.annual.runner._write_parquet_atomic',
                        lambda df, path, logger: written.setdefault((path.parent.name, path.name), df.copy()))
    coupled = _run_one_scenario(native_inputs(shared), cfg, 0, 1234, tmp_path)
    result = evaluate_annual_inventory(cfg, science_inputs(shared), inventory, np.random.default_rng(1234), LOGGER,
                                       feedlot_practice_codes=declaration)
    assert result == evaluate_annual_inventory(cfg, science_inputs(shared), inventory, np.random.default_rng(1234), LOGGER,
                                                feedlot_practice_codes=declaration)
    assert inventory == snapshot
    assert inventory['total_cost_usd'] is None
    for pol in shared['pollutants']:
        row = result[f'{pol}_export']['O1']
        expected = coupled[(pol, 'O1', 'count', 'total')][0][2]
        assert row['baseline'] - row['scenario'] == pytest.approx(expected, abs=1e-9)
    assert result['TN_export']['O1']['baseline'] > 0
    # The empty inventory provides the same AFO-inclusive baseline.
    empty = deepcopy(inventory)
    empty.update(placements=[], bmp_count=0, total_cost_usd=0.)
    no_bmp = evaluate_annual_inventory(cfg, science_inputs(shared), empty, np.random.default_rng(1234), LOGGER,
                                       feedlot_practice_codes=declaration)
    for pol in shared['pollutants']:
        row = no_bmp[f'{pol}_export']['O1']
        assert row['scenario'] == row['baseline'] == result[f'{pol}_export']['O1']['baseline']


def _separate_receiver(shared):
    afo = shared['afo_inputs']
    afo['fields'] = [{'afo_id': 'demo', 'pid': 'P2'}]
    afo['geometry']['P2'] = box(100, 0, 200, 100)
    afo['area_ha']['P2'] = 1.
    afo['eligible']['P2'] = True
    afo['hydrology']['P2'] = {'annual_precip_mm': 1000., 'annual_runoff_mm': 200.}
    shared.update(parcel_ids=['P1', 'P2'], pid_to_index={'P1': 0, 'P2': 1},
                  parcel_area_ha=np.ones(2), parcel_perim_m=np.full(2, 100.),
                  parcel_out_oids=[['O1'], ['O2']], parcel_up_idxs=[[], []],
                  outlet_oids=['O1', 'O2'],
                  pollutant_load_rate_stats=shared['pollutant_load_rate_stats'] * 2)
    shared['delivery_coeffs'][('P2', 'O2')] = {
        'sdr_f_to_s': .5, 'sdr_s_to_o': 1., 'ndr_f_to_s': .25, 'ndr_s_to_o': 1.}


def test_feedlot_recovery_is_signed_at_receiving_outlet(tmp_path):
    shared = _payload('statistical')
    _separate_receiver(shared)
    cfg = _config(tmp_path)
    inventory = _inventory(shared)
    result = evaluate_annual_inventory(cfg, science_inputs(shared), inventory, np.random.default_rng(1234), LOGGER,
                                       feedlot_practice_codes=[340])
    tn = result['TN_export']
    assert tn['O1']['scenario'] < tn['O1']['baseline']
    assert tn['O2']['scenario'] > tn['O2']['baseline']
    no_recovery = deepcopy(shared)
    no_recovery['afo_inputs'].pop('feedlot_manure_effects')
    without = evaluate_annual_inventory(cfg, science_inputs(no_recovery), inventory, np.random.default_rng(1234), LOGGER,
                                        feedlot_practice_codes=[340])
    assert without['TN_export']['O2']['scenario'] == pytest.approx(tn['O2']['baseline'])
    # Complete BMP failure prevents direct removal and additional recovery.
    cfg.update(bmp_fail_rate=1., bmp_fail_reduction=0.)
    failed = evaluate_annual_inventory(cfg, science_inputs(shared), inventory, np.random.default_rng(1234), LOGGER,
                                       feedlot_practice_codes=[340])
    for metric in failed.values():
        for row in metric.values():
            assert row['scenario'] == pytest.approx(row['baseline'])


@pytest.mark.parametrize('codes', [None, [], [590], [340, 340], [True], '340'])
def test_feedlot_declaration_required(codes, tmp_path):
    shared = _payload('statistical')
    with pytest.raises(ValueError, match='feedlot_practice_codes'):
        evaluate_annual_inventory(_config(tmp_path), science_inputs(shared), _inventory(shared),
                                  np.random.default_rng(1), LOGGER, feedlot_practice_codes=codes)


def test_feedlot_cannot_be_placed_on_receiving_field(tmp_path):
    shared = _payload('statistical')
    _separate_receiver(shared)
    with pytest.raises(ValueError, match='requires an AFO host'):
        evaluate_annual_inventory(_config(tmp_path), science_inputs(shared), _inventory(shared, 'P2'),
                                  np.random.default_rng(1), LOGGER, feedlot_practice_codes=[340])


def test_afo_sqlite_inputs_closed_and_read_only(tmp_path, monkeypatch):
    import sqlite3
    from test_afo_mass import _mass_package, _load
    from basin_bmp_sim.science.afo import inputs

    package = _mass_package(tmp_path)
    parcel_package = tmp_path / 'parcels.gpkg'
    with sqlite3.connect(parcel_package) as conn:
        conn.execute('CREATE TABLE parcel_huc12 (pid INTEGER, huc_id TEXT)')
    connect = sqlite3.connect
    connections = []

    def tracked(*args, **kwargs):
        conn = connect(*args, **kwargs)
        connections.append(conn)
        assert kwargs.get('uri') and args[0].endswith('?mode=ro')
        with pytest.raises(sqlite3.OperationalError, match='readonly'):
            conn.execute('CREATE TABLE forbidden (value INTEGER)')
        return conn

    monkeypatch.setattr(inputs.sqlite3, 'connect', tracked)
    _load(package, mode='statistical', parcel_path=parcel_package)
    assert len(connections) == 2
    for conn in connections:
        with pytest.raises(sqlite3.ProgrammingError, match='closed'):
            conn.execute('SELECT 1')
