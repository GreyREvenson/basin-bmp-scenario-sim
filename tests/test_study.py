"""Study orchestration over existing model-independent runners."""
import json
from pathlib import Path

import pytest
import yaml

from basin_bmp_sim.execution import study
from basin_bmp_sim.execution import stream_inventory
from basin_bmp_sim.execution.analyze_inventory import analyze_strategies
from test_streaming_ensemble import _write, _counts


def _study(tmp, workflow='streaming'):
    s, e, cfg = _write(tmp, nested=True)
    s2 = tmp / 'strategy2.yaml'
    second = yaml.safe_load(s.read_text())
    second['max_placements'] = 2
    s.write_text(yaml.safe_dump(second), encoding='utf-8')
    second['max_placements'] = 1
    s2.write_text(yaml.safe_dump(second), encoding='utf-8')
    spec = {'schema_version': 1, 'workflow': workflow, 'evaluation': e.name,
            'strategies': [{'name': 'first', 'strategy': s.name}, {'name': 'second', 'strategy': s2.name}],
            'analysis': {'budget_usd': 200, 'cost_effectiveness': {'metric': 'recharge_volume',
                         'location': 'basin', 'quantity': 'change', 'direction': 'increase'},
                         'objectives': [{'metric': 'recharge_volume', 'location': 'basin',
                                         'quantity': 'scenario', 'direction': 'increase'}],
                         'scientific_comparability_confirmed': True},
            'plots': {'kinds': ['distribution', 'tradeoff'], 'metric': 'recharge_volume', 'location': 'basin'}}
    if workflow == 'streaming':
        spec['streaming'] = {'retention': 'summary', 'batch_size': 2, 'quantile_sample_size': 100}
    else:
        spec['gis_tables'] = True
    path = tmp / 'study.yaml'
    path.write_text(yaml.safe_dump(spec), encoding='utf-8')
    return path, spec, cfg


def _read(path):
    return json.loads(path.read_text(encoding='utf-8'))


@pytest.mark.parametrize('workflow', ['streaming', 'decoupled'])
def test_run_and_report_study(tmp_path, monkeypatch, workflow):
    pytest.importorskip('matplotlib')
    config, spec, ev = _study(tmp_path, workflow)
    out = tmp_path / 'out'
    manifest = study.run_study(config, out)
    assert _read(manifest)['status'] == 'complete'
    assert not (out / 'report').exists()
    paths = yaml.safe_load((out / 'analysis.yaml').read_text(encoding='utf-8'))
    assert paths['targets'] == ev['targets']
    assert paths['budget_usd'] == spec['analysis']['budget_usd']
    assert [s['name'] for s in paths['strategies']] == ['first', 'second']
    if workflow == 'streaming':
        assert _counts(out / 'runs/first') == (0, 0)
        assert _counts(out / 'runs/second') == (0, 0)
        assert study.run_study(config, out, resume=True) == manifest
    else:
        assert (out / 'runs/first/inventories/placements.csv').is_file()
        assert len(list((out / 'runs/first/evaluation').glob('evaluation_*.json'))) == 48
    # No model inputs or execution needed for reporting.
    for p in ('study.yaml', 'strategy.yaml', 'strategy2.yaml', 'evaluation.yaml'):
        (tmp_path / p).unlink()
    def fail(*args, **kwargs):
        pytest.fail('Reporting must not execute a simulation')
    for name in ('stream_ensemble', 'generate_inventories', 'evaluate_ensemble'):
        monkeypatch.setattr(study, name, fail)
    original = analyze_strategies(out / 'analysis.yaml', tmp_path / 'direct.json')
    report = study.report_study(out)
    assert _read(report)['status'] == 'complete'
    assert _read(report.parent / 'decision_report.json') == _read(original)
    index = _read(report.parent / 'figures/plot_index.json')
    assert index['plots'] and all(p['kind'] in spec['plots']['kinds'] for p in index['plots'])
    assert all((report.parent / 'figures' / p['file']).is_file() for p in index['plots'])
    with pytest.raises(ValueError, match='new'):
        study.report_study(out)
    assert study.report_study(out, tmp_path / 'other_report').is_file()


def test_resume_partial_study(tmp_path, monkeypatch):
    config, _, _ = _study(tmp_path)
    original = stream_inventory._Worker.evaluate
    def fail(self, i):
        # Interrupt only the second strategy, after the first batch commits.
        if self.strategy.max_placements == 1 and i == 5:
            raise RuntimeError('interrupted')
        return original(self, i)
    monkeypatch.setattr(stream_inventory._Worker, 'evaluate', fail)
    out = tmp_path / 'out'
    with pytest.raises(RuntimeError, match='interrupted'):
        study.run_study(config, out)
    assert (out / 'runs/first/run_manifest.json').is_file()
    assert (out / 'runs/second/stream.sqlite').is_file()
    assert not (out / 'study_manifest.json').exists()
    with pytest.raises((ValueError, FileNotFoundError)):
        study.report_study(out)
    # A changed input is refused before a later strategy can be resumed.
    s = tmp_path / 'strategy2.yaml'
    raw = s.read_bytes()
    s.write_bytes(raw + b'\n# changed\n')
    with pytest.raises(ValueError, match='differ'):
        study.run_study(config, out, resume=True)
    s.write_bytes(raw)
    monkeypatch.setattr(stream_inventory._Worker, 'evaluate', original)
    before = (out / 'runs/first/run_manifest.json').read_bytes()
    study.run_study(config, out, resume=True)
    assert (out / 'runs/first/run_manifest.json').read_bytes() == before
    fresh = tmp_path / 'fresh'
    study.run_study(config, fresh)
    for name in ('first', 'second'):
        rel = Path('runs') / name / 'summary.json'
        assert _read(out / rel) == _read(fresh / rel)


@pytest.mark.parametrize('problem', ['duplicate', 'traversal', 'invalid_plot', 'target_duplicate', 'unconfirmed'])
def test_study_configuration_validation(tmp_path, problem):
    config, spec, _ = _study(tmp_path)
    if problem == 'duplicate':
        spec['strategies'][1]['name'] = 'FIRST'
    elif problem == 'traversal':
        spec['strategies'][0]['name'] = '../outside'
    elif problem == 'invalid_plot':
        spec['plots']['metric'] = 'undeclared'
    elif problem == 'target_duplicate':
        spec['analysis']['targets'] = []
    else:
        spec['analysis']['scientific_comparability_confirmed'] = False
    config.write_text(yaml.safe_dump(spec), encoding='utf-8')
    with pytest.raises(ValueError):
        study.run_study(config, tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_tampered_study_artifacts_rejected(tmp_path):
    config, _, _ = _study(tmp_path)
    out = tmp_path / 'out'
    study.run_study(config, out)
    child = out / 'runs/second/run_manifest.json'
    raw = child.read_bytes()
    child.write_bytes(raw + b' ')
    with pytest.raises(ValueError, match='differ'):
        study.report_study(out)
    child.write_bytes(raw)
    analysis = out / 'analysis.yaml'
    analysis.write_bytes(analysis.read_bytes() + b'\n# changed\n')
    with pytest.raises(ValueError, match='differ'):
        study.report_study(out)
    assert not (out / 'report').exists()
