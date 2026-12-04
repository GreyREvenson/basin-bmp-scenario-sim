"""Evaluator resources are closed across serial and spawned streaming work."""
from concurrent.futures import Future
from contextlib import closing
import gc
import json
import multiprocessing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
import yaml

from basin_bmp_sim.execution.stream_inventory import stream_ensemble
from basin_bmp_sim.execution.stream_workers import _finish_sessions, _request_inventory, _SessionDisconnected
from basin_bmp_sim.outputs.streaming import iter_retained_evaluations
from stream_lifecycle_evaluator import metric_declarations
from test_inventory_evaluation import strategy


def _inputs(tmp_path, *, experiment=False, **parameters):
    strategy_config = strategy()
    strategy_config['n_realizations'] = 5
    strategy_path = tmp_path / 'strategy.yaml'
    strategy_path.write_text(yaml.safe_dump(strategy_config), encoding='utf-8')
    markers = tmp_path / 'resources'
    config = {
        'schema_version': 1, 'evaluation_base_seed': 97,
        'factory': 'stream_lifecycle_evaluator:create_evaluator',
        'parameters': {'marker_dir': str(markers), **parameters},
        'metrics': metric_declarations(parameters.get('location_count', 1)),
    }
    if experiment:
        config['experiment'] = {
            'parameter_sets': 2, 'replicates': 2,
            'parameter_draws': {'offset': {
                'classification': 'epistemic', 'distribution': 'uniform', 'low': 0, 'high': 1,
            }},
        }
    evaluation_path = tmp_path / 'evaluation.yaml'
    evaluation_path.write_text(yaml.safe_dump(config), encoding='utf-8')
    return strategy_path, evaluation_path, markers


def _resource_records(markers):
    return [[json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]
            for path in sorted(markers.glob('*.jsonl'))]


def _assert_closed(records):
    assert records
    for events in records:
        assert events[0]['event'] == 'open'
        assert events[-1]['event'] == 'close'
        assert sum(event['event'] == 'close' for event in events) == 1
        assert not Path(events[0]['resource']).exists()


@pytest.mark.parametrize('operation', ['request', 'shutdown'])
def test_failed_session_send_releases_serialization_buffer(monkeypatch, operation):
    """A failed pipe write must not leave exported BytesIO buffers in its traceback."""
    gc.collect()
    unraisable = []
    monkeypatch.setattr(sys, 'unraisablehook', lambda info: unraisable.append(
        (type(info.exc_value).__name__, str(info.exc_value))
    ))

    def fail_send():
        connection, peer = multiprocessing.Pipe()
        peer.close()
        with closing(connection):
            if operation == 'request':
                with pytest.raises(_SessionDisconnected) as failure:
                    _request_inventory(connection, 0, 1)
                assert isinstance(failure.value.__cause__, OSError)
            else:
                finished = Future()
                finished.set_result(None)
                with pytest.raises(OSError):
                    _finish_sessions([connection], [finished], None)

    fail_send()
    # Exception tracebacks retain send frames until cyclic garbage collection.
    # With Connection.send on Python 3.13 these frames can hold an exported
    # BytesIO buffer, whose finalizer then emits an unrelated cleanup warning.
    gc.collect()
    assert unraisable == []


@pytest.mark.parametrize('workers', [1, 2])
def test_stream_prepares_once_per_parameter_set_and_session_then_closes(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, experiment=True)
    output = tmp_path / 'output'
    stream_ensemble(source, evaluation, output, workers=workers, batch_size=2, retention='detailed')
    records = _resource_records(markers)
    _assert_closed(records)
    assert len(records) == 2 * workers
    assert sum(event['event'] == 'evaluate' for events in records for event in events) == 20
    assert len(list(iter_retained_evaluations(output))) == 20
    # A completed resume should not open a model or touch its resources.
    stream_ensemble(source, evaluation, output, workers=workers, batch_size=1, retention='detailed', resume=True)
    assert _resource_records(markers) == records


@pytest.mark.parametrize('workers', [1, 2])
def test_failed_batch_closes_every_session_without_publishing_partial_results(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, fail_at=3)
    output = tmp_path / 'output'
    with pytest.raises(RuntimeError, match='fixture evaluation failed'):
        stream_ensemble(source, evaluation, output, workers=workers, batch_size=2, retention='detailed')
    _assert_closed(_resource_records(markers))
    assert not (output / 'run_manifest.json').exists()
    with closing(sqlite3.connect(output / 'stream.sqlite')) as database:
        assert database.execute('SELECT next_index FROM checkpoint').fetchone() == (2,)
        assert database.execute('SELECT COUNT(*) FROM evaluations').fetchone() == (2,)


@pytest.mark.parametrize('workers', [1, 2])
def test_partial_parameter_preparation_closes_previously_opened_evaluators(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, experiment=True, fail_second_preparation=True)
    output = tmp_path / 'output'
    with pytest.raises(RuntimeError, match='fixture preparation failed'):
        stream_ensemble(source, evaluation, output, workers=workers)
    records = _resource_records(markers)
    _assert_closed(records)
    assert all(len(events) == 2 for events in records)
    assert not (output / 'run_manifest.json').exists()


@pytest.mark.parametrize('workers', [1, 2])
def test_invalid_prepared_evaluator_still_closes(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, invalid_metrics=True)
    output = tmp_path / 'output'
    with pytest.raises(ValueError, match='metric_specs'):
        stream_ensemble(source, evaluation, output, workers=workers)
    _assert_closed(_resource_records(markers))
    assert not (output / 'run_manifest.json').exists()


@pytest.mark.parametrize('workers', [1, 2])
def test_close_failure_is_observable_and_prevents_complete_publication(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, fail_close=True)
    output = tmp_path / 'output'
    with pytest.raises(RuntimeError, match='fixture cleanup failed'):
        stream_ensemble(source, evaluation, output, workers=workers)
    _assert_closed(_resource_records(markers))
    assert not (output / 'run_manifest.json').exists()
    assert not (output / 'summary.json').exists()


@pytest.mark.parametrize('workers', [1, 2])
def test_cleanup_failure_does_not_replace_evaluation_failure(tmp_path, workers):
    source, evaluation, markers = _inputs(tmp_path, fail_at=3, fail_close=True)
    output = tmp_path / 'output'
    with pytest.raises(RuntimeError, match='fixture evaluation failed'):
        stream_ensemble(source, evaluation, output, workers=workers, batch_size=2)
    _assert_closed(_resource_records(markers))
    assert not (output / 'run_manifest.json').exists()


@pytest.mark.parametrize('stage', ['startup', 'evaluation'])
def test_abrupt_worker_exit_does_not_deadlock_streaming_shutdown(tmp_path, stage):
    source, evaluation, _ = _inputs(tmp_path, **({'die_at': 2} if stage == 'evaluation' else {}))
    output = tmp_path / 'output'
    repo = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(repo / 'src'), str(repo / 'tests')]))
    code = (
        'import sys\n'
        'from basin_bmp_sim.execution import stream_inventory, stream_workers\n'
        'if __name__ == "__main__":\n'
        '    if sys.argv[4] == "startup":\n'
        '        from stream_lifecycle_evaluator import exit_during_session_startup\n'
        '        stream_workers._run_worker_session = exit_during_session_startup\n'
        '    stream_inventory.stream_ensemble(*sys.argv[1:4], workers=2, batch_size=2)\n'
    )
    result = subprocess.run(
        [sys.executable, '-c', code, str(source), str(evaluation), str(output), stage],
        env=env, capture_output=True, text=True, timeout=25,
    )
    assert result.returncode != 0
    assert 'BrokenProcessPool' in result.stderr
    assert not (output / 'run_manifest.json').exists()


def test_parent_failure_drains_large_pending_reply_and_closes_sessions(tmp_path):
    source, evaluation, markers = _inputs(tmp_path, location_count=20000, wait_for_release_at=2)
    output = tmp_path / 'output'
    repo = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(repo / 'src'), str(repo / 'tests')]))
    # Worker 2 cannot produce its reply until the parent consumes worker 1's
    # reply and fails. Shutdown must drain the large reply before joining it.
    code = (
        'import pickle, sys\n'
        'from pathlib import Path\n'
        'from basin_bmp_sim.analysis import streaming_summary\n'
        'from basin_bmp_sim.execution.stream_inventory import stream_ensemble\n'
        'def fail_update(state, inventory, rows, *args, **kwargs):\n'
        '    assert inventory["realization_id"] == 1\n'
        '    assert len(pickle.dumps(rows)) > 500000\n'
        '    Path(sys.argv[4]).joinpath("release").touch()\n'
        '    raise RuntimeError("parent analysis failed")\n'
        'if __name__ == "__main__":\n'
        '    streaming_summary.update = fail_update\n'
        '    stream_ensemble(*sys.argv[1:4], workers=2, batch_size=2)\n'
    )
    result = subprocess.run(
        [sys.executable, '-c', code, str(source), str(evaluation), str(output), str(markers)],
        env=env, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert 'parent analysis failed' in result.stderr
    records = _resource_records(markers)
    assert len(records) == 2
    _assert_closed(records)
    assert any(event['event'] == 'released' and event['realization_id'] == 2
               for events in records for event in events)
    assert not (output / 'run_manifest.json').exists()
    with closing(sqlite3.connect(output / 'stream.sqlite')) as database:
        assert database.execute('SELECT next_index FROM checkpoint').fetchone() == (0,)
        assert database.execute('SELECT COUNT(*) FROM evaluations').fetchone() == (0,)
