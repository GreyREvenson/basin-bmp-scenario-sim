"""Regression coverage for Windows atomic publication in independent workflows."""
import json
from pathlib import Path

import pytest
import yaml

from basin_bmp_sim.common import paths
from basin_bmp_sim.execution.evaluate_inventory import evaluate_ensemble
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.execution.stream_inventory import stream_ensemble
from basin_bmp_sim.outputs.streaming import iter_retained_evaluations
from test_inventory_evaluation import strategy, config


def _windows_denial(code):
    exc = PermissionError(13, 'Access is denied')
    exc.winerror = code
    return exc


@pytest.mark.parametrize('workflow', ['generation', 'evaluation', 'streaming'])
@pytest.mark.parametrize('code', [5, 32])
def test_independent_manifest_publication_retries(tmp_path, monkeypatch, workflow, code):
    s, e = tmp_path / 's.yaml', tmp_path / 'e.yaml'
    s.write_text(yaml.safe_dump(strategy()), encoding='utf-8')
    e.write_text(yaml.safe_dump(config()), encoding='utf-8')
    inv, out = tmp_path / 'inv', tmp_path / 'out'
    if workflow == 'evaluation':
        generate_inventories(s, inv)
    destination = out / 'run_manifest.json'
    original = Path.replace
    attempts, delays = [], []

    def replace(source, target):
        if target == destination:
            attempts.append(source)
            if len(attempts) <= 2:
                if workflow != 'streaming':
                    assert json.loads(target.read_text(encoding='utf-8'))['status'] == 'incomplete'
                else:
                    assert not target.exists()
                raise _windows_denial(code)
        return original(source, target)

    monkeypatch.setattr(Path, 'replace', replace)
    monkeypatch.setattr(paths, 'sleep', delays.append)
    if workflow == 'generation':
        manifest = generate_inventories(s, out)
    elif workflow == 'evaluation':
        manifest = evaluate_ensemble(e, inv, out)
    else:
        manifest = stream_ensemble(s, e, out, retention='compact')
        assert len(list(iter_retained_evaluations(out))) == 3
    assert manifest == destination
    assert json.loads(manifest.read_text(encoding='utf-8'))['status'] == 'complete'
    assert len(attempts) == 3
    assert delays == [0.05, 0.1]
    assert not attempts[-1].exists()


@pytest.mark.parametrize('code,expected_attempts', [(5, 7), (32, 7), (None, 1)])
def test_failed_evaluation_publication_leaves_incomplete_manifest(tmp_path, monkeypatch, code, expected_attempts):
    s, e = tmp_path / 's.yaml', tmp_path / 'e.yaml'
    s.write_text(yaml.safe_dump(strategy()), encoding='utf-8')
    e.write_text(yaml.safe_dump(config()), encoding='utf-8')
    inv, out = tmp_path / 'inv', tmp_path / 'ev'
    generate_inventories(s, inv)
    destination = out / 'run_manifest.json'
    original = Path.replace
    calls, delays = [], []

    def denied(source, target):
        if target == destination:
            calls.append(target)
            assert json.loads(target.read_text(encoding='utf-8'))['status'] == 'incomplete'
            if code is None:
                raise PermissionError('ordinary permission denial')
            raise _windows_denial(code)
        return original(source, target)

    monkeypatch.setattr(Path, 'replace', denied)
    monkeypatch.setattr(paths, 'sleep', delays.append)
    with pytest.raises(PermissionError):
        evaluate_ensemble(e, inv, out)
    assert len(calls) == expected_attempts
    assert len(delays) == expected_attempts - 1
    assert json.loads(destination.read_text(encoding='utf-8'))['status'] == 'incomplete'
