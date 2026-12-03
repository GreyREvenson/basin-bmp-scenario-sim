"""Importable evaluator faults for acceptance and spawned verification tests."""
from __future__ import annotations

import json
from pathlib import Path

from reference_backend.inventory_demo import create_evaluator as create_demo


class ProbeEvaluator:
    def __init__(self, parameters, assets):
        self.options = {key: parameters.pop(key) for key in ('leak_state', 'fail_close', 'marker_file') if key in parameters}
        self.delegate = create_demo(parameters, assets)
        self.metric_specs = self.delegate.metric_specs
        self.calls = 0

    def __call__(self, inventory, rng):
        self.calls += 1
        result = self.delegate(inventory, rng)
        if self.options.get('leak_state'):
            result['recharge_volume']['basin']['scenario'] += self.calls
        return result

    def close(self):
        if 'marker_file' in self.options:
            with Path(self.options['marker_file']).open('a', encoding='utf-8') as stream:
                stream.write(json.dumps({'closed_after_calls': self.calls}) + '\n')
        if self.options.get('fail_close'):
            raise RuntimeError('injected evaluator close failure')


def create_evaluator(parameters, input_files):
    return ProbeEvaluator(parameters, input_files)
