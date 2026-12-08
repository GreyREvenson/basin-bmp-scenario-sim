"""Explicit feedlot BMP manure recovery and source-aware field coupling."""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.science.annual.state import AnnualResponseState
from basin_bmp_sim.science.afo.feedlot_recovery import apply_afo_feedlot_manure_effect
from basin_bmp_sim.config.annual.afo import load_afo_inputs
from basin_bmp_sim.science.afo.mass_balance import initialize_mass_balance
from basin_bmp_sim.science.bmp_response.pathway_efficiency import _apply_pathway_reduction
from basin_bmp_sim.execution.annual.runner import _run_one_scenario
from annual_input_fixtures import native_inputs
from test_afo import _ctx, _parcels
from test_afo_mass import _mass_package, _load
from test_plet_end_to_end_regression import _config, _single_mass_afo_payload


def _with_recovery(path, *, gain=0.5, collection=None, cps=313):
    """Add feedlot manure-recovery effects to the synthetic input package.

    Parameters
    ----------
    path : pathlib.Path
        Filesystem location read or written by the helper.
    gain : float, optional
        Gain supplied by the fixture or patched caller. Defaults to ``0.5``.
    collection : object, optional
        Collection supplied by the fixture or patched caller. Defaults to ``None``.
    cps : int, optional
        Conservation practice code selected for the test. Defaults to ``313``.

    Returns
    -------
    pathlib.Path
        Constructed or selected ``path`` fixture value.
    """
    with sqlite3.connect(path) as conn:
        pd.DataFrame([dict(afo_id="A1", cps=cps,
                           additional_collection_fraction=gain)]).to_sql(
                               "afo_feedlot_manure_effects", conn, index=False)
        if collection is not None:
            conn.execute("UPDATE afo_manure_management SET collection_fraction=?", (collection,))
    return path


@pytest.mark.parametrize("mode", ["statistical", "plet_rusle"])
@pytest.mark.parametrize("collection", [0.0, 0.8])
def test_collection_gain_increases_field_mass_even_at_zero_baseline(tmp_path, mode, collection):
    """Verify collection gain increases field mass even at zero baseline.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    mode : str
        Scientific or execution mode selected for this test case.
    collection : float
        Collection selected by the parameterized test.
    """
    path = _with_recovery(_mass_package(tmp_path), collection=collection)
    inp = _load(path, mode=mode, feedlot_bmp_cps=[313])
    ctx = _ctx(inp)
    ctx.parcel_ids = ['1', '2', '3', '4']
    ctx.parcel_area_ha = np.ones(4)
    if mode == 'plet_rusle':
        from test_afo import _state
        state = _state()
        response = AnnualResponseState(state.pathway_load_rates)
        _, ledger = initialize_mass_balance(ctx, response_state=response, state=state)
    else:
        response = AnnualResponseState(np.ones((4, 2, 2)))
        _, ledger = initialize_mass_balance(ctx, response_state=response)
    before = response.afo.manure_pathway_rates.copy()
    current = response.pathway_load_rates.sum(axis=2).copy()
    changes = apply_afo_feedlot_manure_effect(ctx, '1', 313, current, response_state=response)
    expected_collection = collection + (1 - collection) * 0.5
    assert response.afo.operations['A1']['current_collection'] == pytest.approx(expected_collection)
    if collection > 0:
        assert response.afo.manure_pathway_rates[2, 0, 0] == pytest.approx(
            before[2, 0, 0] * expected_collection / collection)
    else:
        assert before.sum() == 0
        assert response.afo.manure_pathway_rates[2, 0, 0] > 0
    assert len(changes) == 4  # two fields x two nutrients
    assert np.allclose(response.pathway_load_rates.sum(axis=2), current)
    assert response.afo.effect_records[-1]['added_available_tn_kg'] > 0
    assert sum(r['tn_applied_kg'] for r in ledger) == pytest.approx(
        sum(r['operation_available_tn_kg'] for r in ledger) / len(ledger))


def test_earlier_field_bmp_still_treats_newly_collected_manure(tmp_path):
    """Verify earlier field BMP still treats newly collected manure.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    path = _with_recovery(_mass_package(tmp_path), collection=0)
    ctx = _ctx(_load(path, mode='statistical', feedlot_bmp_cps=[313]))
    ctx.parcel_ids = ['1', '2', '3', '4']
    ctx.parcel_area_ha = np.ones(4)
    response = AnnualResponseState(np.ones((4, 2, 2)))
    initialize_mass_balance(ctx, response_state=response)
    # Full future source also needs the previously installed receiving-field BMP.
    _apply_pathway_reduction(ctx, 2, 0, 1., {'surface': 0.5, 'subsurface': 0.}, response_state=response)
    now = response.pathway_load_rates.sum(axis=2).copy()
    apply_afo_feedlot_manure_effect(ctx, '1', 313, now, response_state=response)
    n_source = next(s for s in response.afo.operations['A1']['sources']
                    if s['parcel_idx'] == 2 and s['pol_idx'] == 0)
    # BMP 50% field reduction is retained even though there was no initial manure.
    assert n_source['current_rate'] == pytest.approx(n_source['full_rate'] * 0.5)
    untreated_full = n_source['full_rate'] / 0.5
    assert n_source['current_rate'] == pytest.approx(untreated_full * 0.25)
    assert response.pathway_load_rates[2, 0, 1] == pytest.approx(1.)


def test_recovery_is_opt_in_and_applies_only_at_configured_host(tmp_path):
    """Verify recovery is opt in and applies only at configured host.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    path = _mass_package(tmp_path)
    ctx = _ctx(_load(path, mode='statistical'))
    ctx.parcel_ids = ['1', '2', '3', '4']
    ctx.parcel_area_ha = np.ones(4)
    response = AnnualResponseState(np.ones((4, 2, 2)))
    initialize_mass_balance(ctx, response_state=response)
    initial = response.afo.manure_pathway_rates.copy()
    loads = response.pathway_load_rates.sum(axis=2).copy()
    assert apply_afo_feedlot_manure_effect(ctx, '1', 313, loads, response_state=response) == []
    assert np.array_equal(initial, response.afo.manure_pathway_rates)


@pytest.mark.parametrize('bad', [(-0.01, 313), (1.01, 313), (0.2, 999)])
def test_invalid_effect_inputs_rejected(tmp_path, bad):
    """Verify invalid effect inputs rejected.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    bad : tuple
        Bad selected by the parameterized test.
    """
    gain, cps = bad
    path = _with_recovery(_mass_package(tmp_path), gain=gain, cps=cps)
    with pytest.raises(ValueError, match='additional_collection_fraction|feedlot_bmp_cps'):
        _load(path, feedlot_bmp_cps=[313])


def test_duplicate_effects_and_legacy_mode_rejected(tmp_path):
    """Verify duplicate effects and legacy mode rejected.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    path = _with_recovery(_mass_package(tmp_path))
    with sqlite3.connect(path) as conn:
        conn.execute('INSERT INTO afo_feedlot_manure_effects SELECT * FROM afo_feedlot_manure_effects')
    with pytest.raises(ValueError, match='Duplicate'):
        _load(path, feedlot_bmp_cps=[313])
    with pytest.raises(ValueError, match='requires mass_based'):
        load_afo_inputs(path, _parcels(), ['TN', 'TP'], method='concentration_increment')


@pytest.mark.parametrize('statistical', [False, True])
def test_scenario_recovery_offsets_feedlot_removal_and_updates_budgets(
        tmp_path, monkeypatch, statistical):
    """Verify scenario recovery offsets feedlot removal and updates budgets.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    statistical : bool
        Whether the fixture selects the statistical formulation.
    """
    written = {}
    monkeypatch.setattr('basin_bmp_sim.common.io._write_parquet_atomic',
                        lambda df, path, logger: written.setdefault((path.parent.name, path.name), df.copy()))
    payload = _single_mass_afo_payload(statistical=statistical)
    payload['afo_inputs']['management'][0]['collection_fraction'] = 0.5
    payload['afo_inputs']['feedlot_manure_effects'] = [
        {'afo_id': 'demo', 'cps': 340, 'additional_collection_fraction': 0.5}]
    result = _run_one_scenario(native_inputs(payload), _config(tmp_path), 0, 1234, tmp_path)
    budget = written[('afo_operation_budgets', 's1.parquet')].iloc[0]
    source = written[('afo_load_components', 's1.parquet')]
    tn = source[source.pollutant == 'TN'].iloc[0]
    bmp = written[('bmps', 's1.parquet')].iloc[0]
    effect = written[('afo_manure_bmp_effects', 's1.parquet')].iloc[0]
    assert budget.final_tn_available_kg == pytest.approx(1.5 * budget.tn_available_kg)
    assert budget.final_tp_available_kg == pytest.approx(1.5 * budget.tp_available_kg)
    assert budget.final_tn_available_kg == pytest.approx(budget.final_tn_applied_kg)
    assert tn.final_manure_field_surface_kg_yr == pytest.approx(1.5 * tn.baseline_manure_field_surface_kg_yr)
    assert tn.final_direct_feedlot_surface_kg_yr == pytest.approx(0.5 * tn.baseline_direct_feedlot_surface_kg_yr)
    assert bmp.induced_manure_tn_kg_yr == pytest.approx(
        tn.final_manure_field_surface_kg_yr - tn.baseline_manure_field_surface_kg_yr)
    assert effect.collection_before == pytest.approx(0.5)
    assert effect.collection_after == pytest.approx(0.75)
    assert result[('TN', 'O1', 'count', 'total')][0][2] == pytest.approx(
        tn.baseline_direct_feedlot_surface_kg_yr - tn.final_direct_feedlot_surface_kg_yr
        - bmp.induced_manure_tn_kg_yr)


def test_recovery_field_load_is_delivered_from_receiver_not_host(tmp_path, monkeypatch):
    """Verify recovery field load is delivered from receiver not host.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    from shapely.geometry import box
    from basin_bmp_sim.common.columns import (
        COL_NDR_F_TO_S,
        COL_NDR_S_TO_O,
        COL_SDR_F_TO_S,
        COL_SDR_S_TO_O,
    )
    written = {}
    monkeypatch.setattr('basin_bmp_sim.common.io._write_parquet_atomic',
                        lambda df, path, logger: written.setdefault((path.parent.name, path.name), df.copy()))
    payload = _single_mass_afo_payload(statistical=True)
    payload['afo_inputs']['management'][0]['collection_fraction'] = 0.5
    payload['afo_inputs']['feedlot_manure_effects'] = [
        {'afo_id': 'demo', 'cps': 340, 'additional_collection_fraction': 0.5}]
    payload['afo_inputs']['fields'] = [{'afo_id': 'demo', 'pid': 'P2'}]
    payload['afo_inputs']['geometry']['P2'] = box(100, 0, 200, 100)
    payload['afo_inputs']['area_ha']['P2'] = 1.0
    payload['afo_inputs']['eligible']['P2'] = True
    payload['afo_inputs']['hydrology']['P2'] = {
        'annual_precip_mm': 1000., 'annual_runoff_mm': 200.}
    payload['parcel_ids'] = ['P1', 'P2']
    payload['pid_to_index'] = {'P1': 0, 'P2': 1}
    payload['parcel_area_ha'] = np.array([1., 1.])
    payload['parcel_perim_m'] = np.array([100., 100.])
    payload['parcel_out_oids'] = [['O1'], ['O2']]
    payload['parcel_up_idxs'] = [[], []]
    payload['outlet_oids'] = ['O1', 'O2']
    payload['pollutant_load_rate_stats'].append(payload['pollutant_load_rate_stats'][0])
    payload['delivery_coeffs'][('P2', 'O2')] = {
        COL_NDR_F_TO_S: 1., COL_NDR_S_TO_O: 1.,
        COL_SDR_F_TO_S: 1., COL_SDR_S_TO_O: 1.}
    records = _run_one_scenario(native_inputs(payload), _config(tmp_path), 0, 1234, tmp_path)
    source = written[('afo_load_components', 's1.parquet')]
    field = source[(source.pid == 'P2') & (source.pollutant == 'TN')].iloc[0]
    assert field.final_manure_field_surface_kg_yr > field.baseline_manure_field_surface_kg_yr
    induced = field.final_manure_field_surface_kg_yr - field.baseline_manure_field_surface_kg_yr
    assert records[('TN', 'O2', 'count', 'total')][0][2] == pytest.approx(-induced)
    assert records[('TN', 'O1', 'count', 'total')][0][2] > 0


def test_sequential_capture_is_bounded_and_failure_scales_gain(tmp_path):
    """Verify sequential capture is bounded and failure scales gain.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    path = _with_recovery(_mass_package(tmp_path), gain=0.5, collection=0.2)
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO afo_feedlot_manure_effects VALUES ('A1', 314, 0.5)")
    ctx = _ctx(_load(path, mode='statistical', feedlot_bmp_cps=[313, 314]))
    ctx.parcel_ids = ['1', '2', '3', '4']
    ctx.parcel_area_ha = np.ones(4)
    response = AnnualResponseState(np.ones((4, 2, 2)))
    initialize_mass_balance(ctx, response_state=response)
    current = response.pathway_load_rates.sum(axis=2).copy()
    apply_afo_feedlot_manure_effect(ctx, '1', 313, current, response_state=response, bmp_effect_scale=0.)
    assert response.afo.operations['A1']['current_collection'] == pytest.approx(0.2)
    apply_afo_feedlot_manure_effect(ctx, '1', 313, current, response_state=response)
    assert response.afo.operations['A1']['current_collection'] == pytest.approx(0.6)
    apply_afo_feedlot_manure_effect(ctx, '1', 314, current, response_state=response)
    assert response.afo.operations['A1']['current_collection'] == pytest.approx(0.8)
