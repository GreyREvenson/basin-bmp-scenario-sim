"""Resource-owning integration fixture importable in spawned workers."""
from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from uuid import uuid4


METRICS = [{
    'name': 'response', 'unit': '1', 'spatial_support': 'study_area',
    'location_ids': ['basin'], 'temporal_support': 'evaluation',
    'paired_baseline': True,
}]


def metric_declarations(location_count=1):
    locations = ['basin'] if location_count == 1 else [f'location-{i}' for i in range(location_count)]
    return [{**METRICS[0], 'location_ids': locations}]


class ResourceEvaluator:
    """Own a real file/work directory, with independent seeded calculations."""

    metric_specs = METRICS
    rng_policy = 'stream-lifecycle-fixture-v1'

    def __init__(self, parameters):
        self.parameters = parameters
        markers = Path(parameters['marker_dir'])
        markers.mkdir(parents=True, exist_ok=True)
        self.record = markers / f'{os.getpid()}-{uuid4().hex}.jsonl'
        self.directory = TemporaryDirectory(prefix='model-', dir=markers)
        self.resource = Path(self.directory.name) / 'session.txt'
        self.handle = self.resource.open('w', encoding='utf-8')
        if 'location_count' in parameters:
            self.metric_specs = metric_declarations(parameters['location_count'])
        if parameters.get('invalid_metrics'):
            self.metric_specs = None
        self._record('open')

    def _record(self, event, **values):
        with self.record.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(dict(event=event, resource=str(self.resource), **values)) + '\n')

    def __call__(self, inventory, rng):
        realization_id = inventory['realization_id']
        self._record('evaluate', realization_id=realization_id)
        self.handle.write(f'{realization_id}\n')
        self.handle.flush()
        if realization_id == self.parameters.get('wait_for_release_at'):
            release = Path(self.parameters['marker_dir']) / 'release'
            deadline = time.monotonic() + 10
            while not release.exists():
                if time.monotonic() > deadline:
                    raise RuntimeError('fixture release timed out')
                time.sleep(0.01)
            self._record('released', realization_id=realization_id)
        if realization_id == self.parameters.get('die_at'):
            os._exit(17)
        if realization_id == self.parameters.get('fail_at'):
            raise RuntimeError('fixture evaluation failed')
        value = inventory['bmp_count'] + self.parameters.get('offset', 0) + float(rng.random())
        return {'response': {location: {'baseline': 0, 'scenario': value}
                             for location in self.metric_specs[0]['location_ids']}}

    def close(self):
        self.handle.close()
        self.directory.cleanup()
        self._record('close')
        if self.parameters.get('fail_close'):
            raise RuntimeError('fixture cleanup failed')


def create_evaluator(parameters, input_files):
    markers = Path(parameters['marker_dir'])
    if parameters.get('fail_second_preparation') and list(markers.glob(f'{os.getpid()}-*.jsonl')):
        raise RuntimeError('fixture preparation failed')
    return ResourceEvaluator(parameters)


def exit_during_session_startup(index, args):
    """Abruptly fail before the pipe-transfer acknowledgement can be sent."""
    if index == 1:
        os._exit(17)
    from basin_bmp_sim.execution.stream_inventory import _run_worker_session
    return _run_worker_session(index, args)
