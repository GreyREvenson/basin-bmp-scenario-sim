"""Independent strategy analysis with physical and scientific denominators."""
import json
from hashlib import sha256

import pytest
import yaml

from basin_bmp_sim.analysis.decision_support import implementation_summary, decision_summary
from basin_bmp_sim.analysis.pareto import pareto_flags
from basin_bmp_sim.execution.analyze_inventory import analyze_strategies
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.evaluate_inventory import evaluate_ensemble
from basin_bmp_sim.execution.stream_inventory import stream_ensemble
from basin_bmp_sim.bmp_generation.strategy import BMPStrategy
from test_inventory_evaluation import strategy, config


def dump(path, value):
    path.write_text(yaml.safe_dump(value), encoding='utf-8')
    return path


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def objective():
    return dict(metric='recharge_volume', location='basin', quantity='change', direction='increase')


def target():
    return dict(name='goal', metric='recharge_volume', location='basin', quantity='change', operator='>=', threshold=10)


def test_spatial_counts_include_zero_parcels_and_distinguish_host_treatment():
    cfg = strategy()
    cfg['parcels'].append(dict(pid='c', area_ha=1, perim_m=100, weight=0, eligible_cps=[]))
    gen = BMPStrategy(cfg)
    first, second = gen.generate(1, 3), gen.generate(2, 4)
    # A custom external design can affect additional parcels; built-in infield cannot.
    for inv in (first, second):
        inv['placements'][0]['design']['family'] = 'custom_multisite'
    first['placements'][0]['design']['treated'].append(dict(pid='c', fraction=.5))
    second['placements'][0]['design']['treated'].append(dict(pid='c', fraction=0))
    report = implementation_summary([first, second], cfg['parcels'], cfg['practices'])
    c = next(row for row in report['parcels'] if row['pid']=='c')
    assert c['host_count']==0 and c['treated_count']==1 and c['treated_fraction_of_inventories']==.5
    assert len(report['eligible_pairs'])==2
    assert report['practices'][0]['inventory_fraction']==1
    assert report['total_cost_usd']['unknown']==2


@pytest.mark.parametrize(('direction', 'sign', 'operator', 'reverse'), [
    ('increase', 1, '>=', '<='), ('decrease', -1, '<=', '>='),
])
def test_budget_bounds_and_cost_effectiveness(direction, sign, operator, reverse):
    def row(cost, change):
        return {'total_cost_usd': cost, 'values': {'recharge_volume': {'basin': {'change': sign * change}}}}
    results = [row(100,20),row(None,21),row(200,20),row(None,-1),row(0,0)]
    goal = dict(target(), operator=operator, threshold=sign * 20)
    cap = dict(goal, name='cap', operator=reverse)
    d = decision_summary(results, [goal, cap], 100, dict(objective(), direction=direction))
    assert d['targets']['goal']['attained'] == 3
    assert d['targets']['cap']['attained'] == 4
    assert d['all_targets']['attained'] == 2
    assert d['joint_budget_targets']['goal']==dict(n=5, attained=1, unknown=1, fraction_lower=.2, fraction_upper=.4)
    assert d['joint_budget_all_targets'] == dict(n=5, attained=1, unknown=0, fraction_lower=.2, fraction_upper=.2)
    assert d['within_budget']['fraction_lower']==.4
    assert d['within_budget']['fraction_upper']==.8
    assert d['cost_effectiveness']['cost_per_beneficial_unit']['mean']==7.5
    assert d['cost_effectiveness']['nonpositive_benefit']==2
    assert d['cost_effectiveness']['unknown_cost_positive_benefit']==1


def test_pareto_multidimensional_and_ties():
    assert pareto_flags([[1,2,3],[1,2,3],[2,3,3],[2,1,2]]) == [True,True,False,True]
    with pytest.raises(ValueError):
        pareto_flags([[1,2],[1]])


@pytest.fixture
def runs(tmp_path):
    s = strategy()
    s['practices'][0]['cost_components']=[{'unit':'usd/project','statistics':{'value':50}}]
    c = config()
    c['parameters'].pop('increment_mm')
    c['experiment']={'parameter_sets':2,'replicates':3,'inventory_ids':[1,3],
                     'parameter_draws':{'increment_mm':{'classification':'epistemic','distribution':'uniform','low':5,'high':15}}}
    generate_inventories(dump(tmp_path/'s.yaml',s),tmp_path/'inv')
    evaluate_ensemble(dump(tmp_path/'e.yaml',c),tmp_path/'inv',tmp_path/'ev')
    analysis = {'schema_version':1,'strategies':[{'name':'one','inventory_dir':'inv','evaluation_dir':'ev'}],
                'targets':[target()],'budget_usd':50,'cost_effectiveness':objective()}
    return analysis


def test_crossed_report_counts_and_conditional_decisions(tmp_path,runs):
    out = analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json')
    row = read(out)['strategies'][0]
    assert row['implementation']['n_inventories']==3
    assert row['evaluated_implementation']['n_inventories']==2
    assert row['evaluated_inventory_ids']==[1,3]
    assert row['decisions']['n_evaluations']==12
    assert row['decisions']['joint_budget_all_targets']['fraction_lower']==1
    assert row['decisions_by_parameter_set']['1']['n_evaluations']==6
    assert row['evaluated_implementation']['total_cost_usd']['known']==2
    assert row['decisions']['cost_effectiveness']['cost_per_beneficial_unit']['n']==12


def test_spatial_only_report(tmp_path,runs):
    a={'schema_version':1,'strategies':[{'name':'physical','inventory_dir':'inv'}]}
    row=read(analyze_strategies(dump(tmp_path/'a.yaml',a),tmp_path/'report.json'))['strategies'][0]
    assert row['implementation']['n_inventories']==3
    assert 'decisions' not in row


def test_strategy_comparison(tmp_path,runs):
    s=strategy()
    s['practices'][0]['cost_components']=[{'unit':'usd/project','statistics':{'value':100}}]
    generate_inventories(dump(tmp_path/'s2.yaml',s),tmp_path/'inv2')
    evaluate_ensemble(tmp_path/'e.yaml',tmp_path/'inv2',tmp_path/'ev2')
    runs['strategies'].append({'name':'two','inventory_dir':'inv2','evaluation_dir':'ev2'})
    runs['objectives']=[objective()]
    runs['scientific_comparability_confirmed']=True
    report=read(analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json'))
    assert report['pareto_nondominated']=={'one':True,'two':False}
    runs['scientific_comparability_confirmed']=False
    with pytest.raises(ValueError,match='confirmation'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'other.json')


def test_pareto_near_tie_preserves_unrounded_objective_means(tmp_path):
    physical = dict(strategy(), n_realizations=1)
    physical['practices'][0]['cost_components'] = [{'unit': 'usd/project', 'statistics': {'value': 50}}]
    physical['parcels'][1]['weight'] = 0  # Parcel b stays untreated.
    source = dump(tmp_path / 'strategy.yaml', physical)
    inventories = tmp_path / 'inventories'
    generate_inventories(source, inventories)
    selector = dict(objective(), quantity='baseline')
    untreated = dict(metric='treated_area_proxy', location='b', quantity='scenario', direction='increase')
    threshold = dict(target(), quantity='baseline', threshold=50)
    targets = [threshold, dict(threshold, name='cap', operator='<=')]
    for name, baseline_mm in [('low', 1), ('high', 1.0000000000001)]:
        evaluation = config()
        evaluation['targets'] = targets
        evaluation['parameters']['baseline_recharge_mm'] = baseline_mm
        path = dump(tmp_path / f'{name}.yaml', evaluation)
        evaluate_ensemble(path, inventories, tmp_path / name)
    stream_ensemble(source, tmp_path / 'low.yaml', tmp_path / 'stream', retention='summary')

    high = dict(name='high', inventory_dir='inventories', evaluation_dir='high')
    low = dict(name='low', inventory_dir='inventories', evaluation_dir='low')
    cases = [
        ('retained', low, None, False),
        ('mixed', dict(name='low', stream_dir='stream'), 12, True),
    ]
    for label, low_source, digits, low_nondominated in cases:
        options = dict(schema_version=1, strategies=[low_source, high], targets=targets,
                       scientific_comparability_confirmed=True, objectives=[untreated, selector, untreated])
        plan = dump(tmp_path / 'analysis.yaml', options)
        report = read(analyze_strategies(plan, tmp_path / f'{label}.json'))
        lower, higher = report['strategies']
        # Recharge volume is 10 times the baseline depth across five hectares.
        assert lower['objective_means'] == [0., 50., 0.]
        assert higher['objective_means'] == [0., 10 * 1.0000000000001 * 5, 0.]
        assert lower['decisions']['all_targets']['attained'] == 1
        assert higher['decisions']['all_targets']['attained'] == 0
        assert report['pareto_significant_digits'] == digits
        assert report['pareto_nondominated'] == {'low': low_nondominated, 'high': True}


@pytest.mark.parametrize('filename',['evaluation_1_1_1.json','evaluation.yaml','summary.json'])
def test_tampered_evaluation_rejected(tmp_path,runs,filename):
    p=tmp_path/'ev'/filename
    p.write_bytes(p.read_bytes()+b' ')
    with pytest.raises(ValueError,match='hash mismatch'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json')
    assert not (tmp_path/'report.json').exists()


@pytest.mark.parametrize('changed', [
    'analysis.yaml', 'inv/strategy.yaml', 'ev/evaluation_1_1_1.json',
    'ev/evaluation_99.json', 'stream/run_manifest.json',
])
def test_analysis_rechecks_sources_before_publishing(tmp_path, runs, monkeypatch, changed):
    from basin_bmp_sim.execution import analyze_inventory

    if changed.startswith('stream/'):
        stream_ensemble(tmp_path / 's.yaml', tmp_path / 'e.yaml', tmp_path / 'stream', retention='summary')
        runs = {'schema_version': 1, 'strategies': [{'name': 'saved', 'stream_dir': 'stream'}]}
    analysis = dump(tmp_path / 'analysis.yaml', runs)
    changed_path = tmp_path / changed
    compare = analyze_inventory.pareto_comparison

    def change_after_reading(*args, **kwargs):
        frontier = compare(*args, **kwargs)
        # Preserve existing JSON/YAML semantics, or add an unexpected evaluation file.
        with changed_path.open('ab') as file:
            file.write(b'\n')
        return frontier

    monkeypatch.setattr(analyze_inventory, 'pareto_comparison', change_after_reading)
    report = tmp_path / 'report.json'
    with pytest.raises(ValueError, match='hash mismatch|changed during analysis'):
        analyze_strategies(analysis, report)
    assert not report.exists()


def test_wrong_identity_even_with_updated_hash(tmp_path,runs):
    p=tmp_path/'ev'/'evaluation_1_1_1.json'
    row=read(p); row['total_cost_usd']=0
    p.write_text(json.dumps(row),encoding='utf-8')
    manifest=tmp_path/'ev'/'run_manifest.json'
    m=read(manifest); m['evaluation_sha256'][p.name]=sha256(p.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(m),encoding='utf-8')
    with pytest.raises(ValueError,match='inventory mismatch'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json')


def test_overlapping_report_rejected(tmp_path,runs):
    with pytest.raises(ValueError,match='overlap'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'inv'/'report.json')


def test_physical_budget_without_evaluation(tmp_path,runs):
    a={'schema_version':1,'budget_usd':49,'strategies':[{'name':'physical','inventory_dir':'inv'}]}
    row=read(analyze_strategies(dump(tmp_path/'a.yaml',a),tmp_path/'report.json'))['strategies'][0]
    assert row['implementation_budget']['fraction_upper']==0


def test_incomplete_grid_rejected(tmp_path,runs):
    (tmp_path/'ev'/'evaluation_1_1_1.json').unlink()
    with pytest.raises(ValueError,match='file set'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json')


def test_unknown_cost_precludes_frontier(tmp_path,runs):
    generate_inventories(dump(tmp_path/'s2.yaml',strategy()),tmp_path/'inv2')
    evaluate_ensemble(tmp_path/'e.yaml',tmp_path/'inv2',tmp_path/'ev2')
    runs['strategies'].append({'name':'two','inventory_dir':'inv2','evaluation_dir':'ev2'})
    runs['objectives']=[objective()]
    runs['scientific_comparability_confirmed']=True
    with pytest.raises(ValueError,match='known costs'):
        analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json')


def test_ordinary_evaluation_and_report_settings(tmp_path,runs):
    evaluate_ensemble(dump(tmp_path/'ordinary.yaml',config()),tmp_path/'inv',tmp_path/'ordinary')
    runs['strategies'][0]['evaluation_dir']='ordinary'
    report=read(analyze_strategies(dump(tmp_path/'a.yaml',runs),tmp_path/'report.json'))
    assert report['targets']==[target()] and report['budget_usd']==50
    assert report['cost_effectiveness']==objective()
    row=report['strategies'][0]
    assert row['decisions']['n_evaluations']==3
    assert row['evaluated_implementation']['n_inventories']==3
    assert 'experiment' not in row
