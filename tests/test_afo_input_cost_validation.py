"""Early AFO input validation and operation-specific feedlot cost quantities."""

from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd
import pytest

from basin_bmp_sim.science.annual.state import AnnualResponseState
from basin_bmp_sim.bmp_generation.costs import feedlot_bmp_cost_quantities
from basin_bmp_sim.config.annual.afo import load_afo_inputs
from basin_bmp_sim.science.afo.excretion import animal_production
from basin_bmp_sim.bmp_generation.costs import _estimate_costs_for_probabilities
from basin_bmp_sim.bmp_generation.costs import _get_bmp_cost
from basin_bmp_sim.common.statistics_validation import validate_named_parameter_stats
from basin_bmp_sim.config.input_distributions import validate_stats_rows
from test_afo import _package, _parcels
from test_afo_mass import _load, _mass_package
from test_cost_units import DummyModel
from test_input_scopes import Logger, inputs, write_tables
from basin_bmp_sim.config.annual.inputs import load_and_validate_all
from basin_bmp_sim.common.columns import COL_COST_COMPONENT, COL_CPS, COL_UNIT
from test_input_distribution_standardization import Ctx


def _alter(path, table, column, value, *, field_type='REAL'):
    """Alter an input-table field to exercise AFO validation.

    Parameters
    ----------
    path : pathlib.Path
        Filesystem location read or written by the helper.
    table : str
        Table name requested by the reader or writer.
    column : str
        Column selected for the input transformation or validation.
    value : object
        Candidate value supplied to the behavior under test.
    field_type : str, optional
        Field type supplied by the fixture or patched caller. Defaults to
        ``'REAL'``.
    """
    with sqlite3.connect(path) as conn:
        cols = {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}
        if column not in cols:
            conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {field_type}')
        conn.execute(f'UPDATE "{table}" SET "{column}"=?', (value,))


@pytest.mark.parametrize('parameter,values,pattern', [
    ('count', {'count_mean': 20, 'count_sd': 2}, 'mixes fixed value'),
    ('count', {'count': None, 'count_value': -5}, 'physical domain'),
    ('count', {'count': None, 'count_mean': 15}, 'mean\\+sd'),
    ('count', {'count': None, 'count_min': 20}, 'both min and max'),
    ('count', {'count': None, 'count_min': 30, 'count_max': 20}, 'min > max'),
    ('count', {'count': None, 'count_mean': 10, 'count_sd': -1}, 'sd must'),
    ('animal_days', {'animal_days': 365, 'animal_days_mean': 180, 'animal_days_sd': 30}, 'mixes fixed value'),
    ('animal_days', {'animal_days_value': 400}, 'physical domain'),
    ('animal_days', {'animal_days_min': 0, 'animal_days_max': 367}, 'physical domain'),
    ('animal_days', {'animal_days_mean': 200}, 'mean\\+sd'),
])
def test_animal_parameters_reject_bad_statistics_before_simulation(tmp_path, parameter, values, pattern):
    """Verify animal parameters reject bad statistics before simulation.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    parameter : str
        Scientific or configuration parameter selected for the test.
    values : dict
        Values selected by the parameterized test.
    pattern : str
        Pattern used to match the expected diagnostic.
    """
    package = _mass_package(tmp_path)
    for col, value in values.items():
        _alter(package, 'afo_animals', col, value)
    with pytest.raises(ValueError, match=pattern):
        _load(package)


def test_valid_bounded_animal_days_normal_is_sampled_within_366(tmp_path):
    """Verify valid bounded animal days normal is sampled within 366.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    _alter(package, 'afo_animals', 'animal_days_mean', 360)
    _alter(package, 'afo_animals', 'animal_days_sd', 100)
    data = _load(package)
    ctx = Ctx(seed=4)
    ctx.afo_inputs = {'excretion_factors': data['excretion_factors']}
    for _ in range(30):
        # Does not raise after validation; physical truncation is applied.
        result = animal_production(ctx, data['animals'], 'A1')
        assert np.isfinite(result['TN'])


def test_count_distribution_accepted_without_base_value(tmp_path):
    """Verify count distribution accepted without base value.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    _alter(package, 'afo_animals', 'count', None)
    _alter(package, 'afo_animals', 'count_mean', 10)
    _alter(package, 'afo_animals', 'count_sd', 2)
    assert _load(package)['animals'][0]['count']['mean'] == 10


@pytest.mark.parametrize('table,field,extra,expected', [
    ('afo_manure_management', 'collection_fraction', {'collection_fraction_mean': .5, 'collection_fraction_sd': .1}, 'mixes fixed value'),
    ('afo_manure_management', 'tn_surface_export_fraction', {'tn_surface_export_fraction_mean': .5, 'tn_surface_export_fraction_sd': .1}, 'mixes fixed value'),
    ('afo_animals', 'tn_kg_1000kg_day', {'tn_kg_1000kg_day': .5, 'tn_kg_1000kg_day_mean': .4, 'tn_kg_1000kg_day_sd': .1}, 'mixes fixed value'),
])
def test_conflict_rejected_in_manure_handling_or_override(tmp_path, table, field, extra, expected):
    """Verify conflict rejected in manure handling or override.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    table : str
        Table name requested by the reader or writer.
    field : str
        Input field whose value or validation is being exercised.
    extra : dict
        Extra selected by the parameterized test.
    expected : str
        Expected result for this parameterized case.
    """
    package = _mass_package(tmp_path)
    for col, value in extra.items():
        _alter(package, table, col, value)
    with pytest.raises(ValueError, match=expected):
        _load(package)


def test_recovery_fraction_reuses_shared_validation(tmp_path):
    """Verify recovery fraction reuses shared validation.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    with sqlite3.connect(package) as con:
        pd.DataFrame([{'afo_id': 'A1', 'cps': 313,
                       'additional_collection_fraction': .2,
                       'additional_collection_fraction_mean': .3,
                       'additional_collection_fraction_sd': .1}]).to_sql(
                           'afo_feedlot_manure_effects', con, index=False)
    with pytest.raises(ValueError, match='mixes fixed value'):
        _load(package, feedlot_bmp_cps=[313])


def test_sampled_field_counts_reject_conflicts(tmp_path):
    """Verify sampled field counts reject conflicts.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _package(tmp_path/'fields.gpkg', allocation='sampled')
    _alter(package, 'afo_operations', 'n_fields_mean', 2.)
    _alter(package, 'afo_operations', 'n_fields_sd', .2)
    with pytest.raises(ValueError, match='mixes fixed value'):
        load_afo_inputs(package, _parcels(), ['TN', 'TP'])


def test_statistical_hydrology_rejects_conflicting_hydrologic_values(tmp_path):
    """Verify statistical hydrology rejects conflicting hydrologic values.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    _alter(package, 'afo_hydrology', 'annual_precip_mm_mean', 900)
    _alter(package, 'afo_hydrology', 'annual_precip_mm_sd', 100)
    with pytest.raises(ValueError, match='mixes fixed value'):
        _load(package, mode='statistical')


def test_standard_model_input_and_named_parameter_use_same_validation():
    """Verify standard model input and named parameter use same validation."""
    with pytest.raises(ValueError, match='mixes fixed value'):
        validate_stats_rows(pd.DataFrame([{'parameter': 'cn', 'value': 60, 'mean': 70, 'sd': 1}]), 'plet_inputs')
    with pytest.raises(ValueError, match='mixes fixed value'):
        validate_named_parameter_stats({'count': 6, 'count_mean': 7, 'count_sd': 1}, 'count', 'AFO')


def test_feedlot_cost_uses_footprint_by_default_not_parcel_area(tmp_path):
    """Verify feedlot cost uses footprint by default not parcel area.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    data = _load(package, feedlot_bmp_cps=[313])
    assert feedlot_bmp_cost_quantities(data, '1', 313) == (.2, None)
    model = DummyModel(pd.DataFrame([
        {COL_CPS: 313, COL_UNIT: 'usd/ha', 'value': 1000},
    ]))
    assert _get_bmp_cost(model, 313, .2, feedlot=True) == pytest.approx(200.)


def test_feedlot_cost_mixed_components_explicit_area_length_and_project(tmp_path):
    """Verify feedlot cost mixed components explicit area length and project.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    with sqlite3.connect(package) as con:
        pd.DataFrame([{'afo_id': 'A1', 'cps': 313,
                       'cost_area_ha': .1, 'cost_length_m': 12}]).to_sql(
                           'afo_feedlot_bmp_cost_dimensions', con, index=False)
    data = _load(package, feedlot_bmp_cps=[313])
    area, length = feedlot_bmp_cost_quantities(data, '1', 313)
    assert area == .1 and length == 12
    rows = pd.DataFrame([
        {COL_CPS: 313, COL_COST_COMPONENT: 'liner', COL_UNIT: 'usd/ha', 'value': 100},
        {COL_CPS: 313, COL_COST_COMPONENT: 'pipe', COL_UNIT: 'usd/m', 'value': 3},
        {COL_CPS: 313, COL_COST_COMPONENT: 'design', COL_UNIT: 'usd/project', 'value': 200},
    ])
    model = DummyModel(rows)
    assert _get_bmp_cost(model, 313, area, feedlot=True, cost_length_m=length) == pytest.approx(246)
    with pytest.raises(ValueError, match='cost_length_m'):
        _get_bmp_cost(model, 313, area, feedlot=True)
    model.data['feedlot_bmp_cps'] = [313]
    model.data['afo_inputs'] = data
    probabilities = _estimate_costs_for_probabilities(model)
    assert probabilities['probability'].iloc[0] == pytest.approx(1.)


def test_feedlot_cost_multiple_operations_sum_areas_and_lengths():
    """Verify feedlot cost multiple operations sum areas and lengths."""
    inputs = {'operations': [
        {'afo_id': 'A1', 'pid': '1', 'feedlot_area_ha': .2},
        {'afo_id': 'A2', 'pid': '1', 'feedlot_area_ha': .15}],
        'feedlot_cost_dimensions': {('A1', 313): {'cost_length_m': 10},
                                    ('A2', 313): {'cost_area_ha': .1, 'cost_length_m': 6}}}
    assert feedlot_bmp_cost_quantities(inputs, '1', 313) == pytest.approx((.3, 16))


def test_invalid_feedlot_cost_dimensions_rejected_at_loading(tmp_path):
    """Verify invalid feedlot cost dimensions rejected at loading.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    with sqlite3.connect(package) as con:
        pd.DataFrame([{'afo_id': 'A1', 'cps': 313, 'cost_area_ha': -1}]).to_sql(
            'afo_feedlot_bmp_cost_dimensions', con, index=False)
    with pytest.raises(ValueError, match='cost_area_ha'):
        _load(package, feedlot_bmp_cps=[313])


def test_missing_length_based_feedlot_cost_dimension_rejected_before_scenarios(inputs, tmp_path):
    """Verify missing length based feedlot cost dimension rejected before scenarios.

    Parameters
    ----------
    inputs : object
        Prepared scientific or physical input fixture used by this regression.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    cfg, paths, _, _ = inputs
    cfg.pop('huc_parameters')
    cfg['pollutants'] = ['TN', 'TP']
    write_tables(paths['domain'], input_pollutant_load_rate=[
        {'pollutant': p, 'pathway': 'surface', 'value': 1} for p in ('TN', 'TP')])
    pd.DataFrame([{'cps': 340, 'pollutant': p, 'pathway': 'surface', 'value': .5}
                  for p in ('TN', 'TP')]).to_csv(cfg['bmp_efficiency'], index=False)
    cfg['animal_operations'] = str(_mass_package(tmp_path))
    cfg['manure_loading'] = {'method': 'mass_based'}
    cfg['feedlot_bmp_cps'] = [340]
    cost_path = tmp_path/'cost.csv'
    pd.DataFrame([{'cps':340, 'unit':'usd/m', 'value':100}]).to_csv(cost_path, index=False)
    cfg['bmp_cost'] = str(cost_path)
    with pytest.raises(ValueError, match='cost_length_m'):
        load_and_validate_all(cfg, Logger())


def test_scenario_bmp_record_uses_feedlot_cost_area_not_host_parcel(inputs, tmp_path, monkeypatch):
    """End-to-end placement calculation without requiring a Parquet engine.

    Parameters
    ----------
    inputs : object
        Prepared scientific or physical input fixture used by this regression.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    import logging
    from pathlib import Path
    from basin_bmp_sim.execution.annual.runner import AnnualEnsembleRunner, _run_one_scenario

    cfg, paths, parcels, _ = inputs
    cfg.pop('huc_parameters')
    cfg['pollutants'] = ['TN', 'TP']
    write_tables(paths['domain'], input_pollutant_load_rate=[
        {'pollutant': p, 'pathway': 'surface', 'value': 1} for p in ('TN', 'TP')])
    pd.DataFrame([{'cps': 340, 'pollutant': p, 'pathway': 'surface', 'value': .5}
                  for p in ('TN', 'TP')]).to_csv(cfg['bmp_efficiency'], index=False)
    cfg['animal_operations'] = str(_mass_package(tmp_path))
    cfg['manure_loading'] = {'method': 'mass_based'}
    cfg['feedlot_bmp_cps'] = [340]
    path = tmp_path/'costs.csv'
    pd.DataFrame([{'cps': 340, 'unit':'usd/ha', 'value':1000},
                  {'cps': 340, 'cost_component':'mobilization', 'unit':'usd/project', 'value':100}]).to_csv(path,index=False)
    cfg['bmp_cost'] = str(path)
    data = load_and_validate_all(cfg, Logger())
    runner = AnnualEnsembleRunner(cfg, data, logging.getLogger('feedlot.cost.integration'))
    written = {}

    def record(df, path, *, logger):
        """Capture an output table for later regression assertions.

        Parameters
        ----------
        df : pandas.DataFrame
            Tabular fixture supplied to the transformation or validator.
        path : pathlib.Path
            Filesystem location read or written by the helper.
        logger : object
            Logger or logger double used to record diagnostic messages.
        """
        written[path.parent.name] = df.copy()

    monkeypatch.setattr('basin_bmp_sim.common.io._write_parquet_atomic', record)
    _run_one_scenario(runner.prepared, cfg, 0, 7, tmp_path/'output')
    records = written['bmps']
    assert len(records) == 1
    assert int(records.iloc[0]['cps']) == 340
    assert records.iloc[0]['pid'] == '1'
    assert records.iloc[0]['cost_usd'] == pytest.approx(300.)


def test_legacy_concentration_mode_samples_prefixed_animal_count(tmp_path):
    """Legacy PLET load calculation uses the sampled count, not a NULL base.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    from test_afo import _ctx, _state
    from basin_bmp_sim.science.afo.concentration_increment import initialize_concentration_increment_baseline

    package = _package(tmp_path/'legacy.gpkg')
    _alter(package, 'afo_animals', 'count', None)
    _alter(package, 'afo_animals', 'count_value', 10)
    data = load_afo_inputs(package, _parcels(), ['TN', 'TP'])
    ctx = _ctx(data)
    state = _state()
    response = AnnualResponseState(state.pathway_load_rates)
    initialize_concentration_increment_baseline(ctx, state, response_state=response)
    assert response.afo.feedlot_pathway_rates[0, 0, 0] > 0


@pytest.mark.parametrize('table,base,extra', [
    ('afo_operations', 'feedlot_area_ha', 'feedlot_area_ha_mean'),
    ('afo_operations', 'paved_pct', 'paved_pct_mean'),
    ('afo_animals', 'factor_tn', 'factor_tn_mean'),
])
def test_fixed_only_afo_fields_reject_ignored_stat_columns(tmp_path, table, base, extra):
    """Verify fixed only AFO fields reject ignored stat columns.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    table : str
        Table name requested by the reader or writer.
    base : str
        Base selected by the parameterized test.
    extra : str
        Extra selected by the parameterized test.
    """
    package = _mass_package(tmp_path)
    _alter(package, table, extra, 3)
    with pytest.raises(ValueError, match='mixes fixed value'):
        _load(package)


def test_feedlot_cost_dimension_rejects_distribution_even_with_other_fixed_dimension(tmp_path):
    """Verify feedlot cost dimension rejects distribution even with other fixed dimension.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    package = _mass_package(tmp_path)
    with sqlite3.connect(package) as con:
        pd.DataFrame([{'afo_id': 'A1', 'cps': 313, 'cost_length_m': 5,
                       'cost_area_ha_mean': .2, 'cost_area_ha_sd': .1}]).to_sql(
                           'afo_feedlot_bmp_cost_dimensions', con, index=False)
    with pytest.raises(ValueError, match='cost_area_ha.*fixed scalar'):
        _load(package, feedlot_bmp_cps=[313])
