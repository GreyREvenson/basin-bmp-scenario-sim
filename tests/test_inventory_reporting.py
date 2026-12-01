"""Optional BMP attribution and graphical reporting, including bounded streaming."""
import copy
import json
import logging

import numpy as np
import pytest
import yaml

from basin_bmp_sim.analysis import trajectories
from basin_bmp_sim.execution import stream_inventory as runner
from basin_bmp_sim.execution.analyze_inventory import analyze_strategies
from basin_bmp_sim.execution.evaluate_inventory import evaluate_ensemble
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.plot_inventory import plot_report
from basin_bmp_sim.interfaces.inventory_evaluation import evaluate_inventory, parse_metrics, validate_impacts, MetricSpec
from basin_bmp_sim.interfaces.annual_inventory_evaluator import evaluate_annual_inventory
from basin_bmp_sim.scenarios.standalone import StandaloneStrategy
from reference_backend.inventory_demo import create_evaluator
from test_inventory_evaluation import config, strategy
from test_streaming_ensemble import _write, _summary, _counts
from test_inventory_decisions import objective
from test_phase2_scenario_generation import _case
from test_annual_inventory_evaluator import _inventory
from test_independent_afo_evaluation import _payload, _separate_receiver, _inventory as afo_inventory, _config


def test_optional_attribution_and_reconciliation():
    cfg = config()
    metrics = parse_metrics(cfg['metrics'])
    inventory = StandaloneStrategy(strategy()).generate(1, 7)
    model = create_evaluator(cfg['parameters'], {})
    plain = evaluate_inventory(inventory, model, metrics, 42)
    row = evaluate_inventory(inventory, model, metrics, 42, attributed_impacts=True)
    assert {k:v for k,v in row.items() if k != 'bmp_impacts'} == plain
    assert row['bmp_impacts'][0]['changes']['recharge_volume']['basin'] == pytest.approx(row['values']['recharge_volume']['basin']['change'])
    bad = copy.deepcopy(row['bmp_impacts'])
    bad[0]['changes']['recharge_volume']['basin'] += 10
    with pytest.raises(ValueError, match='reconcile'):
        validate_impacts(bad, inventory, metrics, row['values'])
    bad[0]['placement_id'] += 1
    with pytest.raises(ValueError, match='order'):
        validate_impacts(bad, inventory, metrics, row['values'])
    with pytest.raises(ValueError, match='does not support'):
        evaluate_inventory(inventory, lambda i,r: model(i,r), metrics, 42, attributed_impacts=True)


@pytest.mark.parametrize('case', ['mixed_budget', 'statistical_multi'])
def test_native_annual_attribution(case, tmp_path):
    shared, cfg, _ = _case(case, tmp_path)
    cfg.update(bmp_fail_rate=0.)
    inv = _inventory()
    def evaluate(i, rng):
        return evaluate_annual_inventory(cfg, shared, i, rng, logging.getLogger(__name__))
    def attributed(i, rng):
        return evaluate_annual_inventory(cfg, shared, i, rng, logging.getLogger(__name__), attributed_impacts=True)
    evaluate.evaluate_with_impacts = attributed
    metrics = tuple(MetricSpec(f'{p}_export', 'kg/yr', 'outlet', ('O1',), 'annual', True) for p in shared['pollutants'])
    row = evaluate_inventory(inv, evaluate, metrics, 7, attributed_impacts=True)
    assert len(row['bmp_impacts']) == inv['bmp_count']
    assert row['values'] == evaluate_inventory(inv, evaluate, metrics, 7)['values']


@pytest.mark.parametrize('mode', ['statistical', 'plet_rusle', 'concentration'])
def test_native_afo_attribution(mode, tmp_path):
    shared = _payload(mode)
    if mode == 'statistical':
        _separate_receiver(shared)
    cfg = _config(tmp_path)
    inv = afo_inventory(shared)
    metrics = tuple(MetricSpec(f'{p}_export', 'kg/yr', 'outlet', tuple(shared['outlet_oids']), 'annual', True) for p in shared['pollutants'])
    def model(i,rng):
        return evaluate_annual_inventory(cfg, shared, i, rng, logging.getLogger(__name__), feedlot_practice_codes=[340])
    def attributed(i,rng):
        return evaluate_annual_inventory(cfg, shared, i, rng, logging.getLogger(__name__), feedlot_practice_codes=[340], attributed_impacts=True)
    model.evaluate_with_impacts = attributed
    row = evaluate_inventory(inv, model, metrics, 42, attributed_impacts=True)
    assert row['values'] == evaluate_inventory(inv, model, metrics, 42)['values']
    if mode == 'statistical':
        assert row['bmp_impacts'][0]['changes']['TN_export']['O1'] < 0
        assert row['bmp_impacts'][0]['changes']['TN_export']['O2'] > 0


def test_trajectory_signed_and_unknown_cost():
    inv = {'placements':[{'cost_usd': 10.}, {'cost_usd': 20.}]}
    row = {'realization_id':1, 'values':{'m':{'L':{'baseline':100., 'scenario':95., 'change':-5.}}},
           'bmp_impacts':[{'changes':{'m':{'L':-10.}}},{'changes':{'m':{'L':5.}}}]}
    t = [{'name':'target','metric':'m','location':'L','quantity':'scenario','operator':'<=','threshold':92.}]
    cfg = {'budgets_usd':[0.,10.,30.], 'sample_size':1}
    state = {}
    trajectories.update(state,cfg,inv,row,t)
    assert trajectories.trajectory(inv,row)['changes']['m']['L'] == [0.,-10.,-5.]
    assert [r['attained'] for r in trajectories.report(state,cfg,t)['budget_attainment']['target']] == [0,1,0]
    inv['placements'][1]['cost_usd'] = None
    trajectories.update(state,cfg,inv,{**row,'realization_id':2},t)
    result = trajectories.report(state,cfg,t)
    assert len(result['sample']) == 1
    assert all(r['unknown'] == 1 for r in result['budget_attainment']['target'])


def test_summary_only_and_decoupled_reporting(tmp_path):
    pytest.importorskip('matplotlib')
    s,e,cfg = _write(tmp_path, nested=True)
    cfg['trajectory'] = {'budgets_usd':[0,100,200], 'sample_size':3}
    e.write_text(yaml.safe_dump(cfg), encoding='utf-8')
    inv,ev,stream = [tmp_path/p for p in ('inv','ev','stream')]
    generate_inventories(s,inv)
    evaluate_ensemble(e,inv,ev)
    runner.stream_ensemble(s,e,stream,retention='summary',workers=2,batch_size=2,
                           budget_usd=100,quantile_sample_size=5,cost_effectiveness=objective())
    assert _counts(stream) == (0,0)
    assert _summary(ev)['trajectories'] == _summary(stream)['trajectories']
    hist = _summary(stream)['distributions']['recharge_volume']['basin']['change']
    assert hist['method'] == 'uniform_reservoir_v1' and sum(hist['counts']) == 5
    analysis = dict(schema_version=1, strategies=[dict(name='decoupled',inventory_dir='inv',evaluation_dir='ev'),
                   dict(name='streaming',stream_dir='stream')], targets=cfg['targets'], budget_usd=100,
                   objectives=[objective()], cost_effectiveness=objective(),scientific_comparability_confirmed=True)
    a = tmp_path/'analysis.yaml'
    a.write_text(yaml.safe_dump(analysis),encoding='utf-8')
    report = analyze_strategies(a,tmp_path/'report.json')
    index = plot_report(report,tmp_path/'plots',metric='recharge_volume',location='basin')
    plots = json.loads(index.read_text())['plots']
    assert {p['kind'] for p in plots} == {'trajectory','budget','distribution','variance','conditional','tradeoff','effectiveness'}
    for p in plots:
        assert '<svg' in (index.parent/p['file']).read_text(encoding='utf-8')
    filtered = plot_report(report,tmp_path/'filtered',kinds=['budget'])
    assert all(p['kind']=='budget' for p in json.loads(filtered.read_text())['plots'])
    with pytest.raises(ValueError, match='new'):
        plot_report(report,tmp_path/'plots')
