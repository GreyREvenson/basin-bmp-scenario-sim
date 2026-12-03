"""Observed contract, repeatability and lifetime probes for inventory evaluators.

No model clock, grid or internal variable API is required. The configured
factory is trusted executable code. These probes do not establish empirical
scientific validity or exhaustive independence from all previous calls.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import platform

from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.execution.evaluation import evaluate_inventory, load_evaluator_factory, open_evaluator
from basin_bmp_sim.execution.experiments import draw_parameter_set
from basin_bmp_sim.verification.evidence_io import write_report
from basin_bmp_sim.verification.release_evidence import content_digest, runtime_identity, source_identity
from basin_bmp_sim.verification.report_contract import ACCEPTANCE_REPORT_SCHEMA_VERSION, ACCEPTANCE_SCOPE
from basin_bmp_sim.verification.study_inputs import prepare_verification_study


class _InjectedFailure(RuntimeError):
    """Exercise cleanup of a successfully prepared evaluator on caller failure."""


class _TrackedEvaluator:
    """Observe lifetime calls while retaining the evaluator's optional methods."""
    def __init__(self, target):
        self.target = target
        self.close_calls = 0
        self.delegated_close_calls = 0
        self.closed = False

    def __getattr__(self, name):
        return getattr(self.target, name)

    def __call__(self, inventory, rng):
        return self.target(inventory, rng)

    @property
    def close(self):
        method = getattr(self.target, 'close', None)
        if method is not None and not callable(method):
            return method  # Preserve the actual contract violation for open_evaluator.
        return self._close

    def _close(self):
        self.close_calls += 1
        method = getattr(self.target, 'close', None)
        if method is not None:
            method()
            self.delegated_close_calls += 1
        self.closed = True


def accept_study(study_path) -> dict:
    """Probe two selected inventories for every configured strategy/parameter set.

    Within one prepared evaluator the call sequence is A, B, A. A new instance
    then repeats A. A third instance executes A and an injected caller failure
    checks the existing optional cleanup path. Scientific outputs are validated
    by the same evaluator boundary used by normal execution.
    """
    prepared = prepare_verification_study(study_path)
    before = source_identity(prepared.source)
    config, experiment = prepared.config, prepared.experiment
    seed = config['evaluation_base_seed']
    factory = load_evaluator_factory(config['factory'])
    attributed = config.get('trajectory') is not None
    cases = []
    for name, strategy, selected in prepared.strategies:
        first, second = selected[:2]
        inventories = {i: strategy.generate(i, strategy.worker_seed(i)) for i in (first, second)}
        original = deepcopy(inventories)
        for parameter_set in range(1, (experiment.parameter_sets if experiment else 1) + 1):
            parameters = dict(config.get('parameters', {}))
            if experiment is not None:
                parameters.update(draw_parameter_set(experiment, seed, parameter_set))
            sessions = []

            def tracked_factory(parameters, assets):
                session = _TrackedEvaluator(factory(parameters, assets))
                sessions.append(session)
                return session

            validated = 0

            def evaluate(evaluator, identifier):
                nonlocal validated
                kwargs = ({'seed_override': experiment_evaluation_seed(seed, parameter_set, identifier, 1)}
                          if experiment else {})
                result = evaluate_inventory(inventories[identifier], evaluator, prepared.metrics, seed,
                                            attributed_impacts=attributed, **kwargs)
                validated += 1
                return result

            lifetime = dict(attributed_impacts=attributed)
            with open_evaluator(tracked_factory, parameters, prepared.assets, prepared.metrics, **lifetime) as evaluator:
                first_result = evaluate(evaluator, first)
                evaluate(evaluator, second)
                repeated = evaluate(evaluator, first)
            with open_evaluator(tracked_factory, parameters, prepared.assets, prepared.metrics, **lifetime) as evaluator:
                fresh = evaluate(evaluator, first)
            try:
                with open_evaluator(tracked_factory, parameters, prepared.assets, prepared.metrics, **lifetime) as evaluator:
                    evaluate(evaluator, first)
                    raise _InjectedFailure('verification cleanup probe')
            except _InjectedFailure:
                pass
            checks = {
                'metric_contract_validated': validated == 5,
                'same_instance_repeat': first_result == repeated,
                'fresh_instance_repeat': first_result == fresh,
                'inventory_isolated': inventories == original,
                'success_lifetimes_closed': all(s.closed and s.close_calls == 1 for s in sessions[:2]),
                'error_lifetime_closed': len(sessions) == 3 and sessions[-1].closed and sessions[-1].close_calls == 1,
            }
            if not all(checks.values()):
                failed = ', '.join(k for k, value in checks.items() if not value)
                raise ValueError(f'Evaluator acceptance failed for {name}, parameter set {parameter_set}: {failed}')
            cases.append({
                'strategy': name, 'parameter_set_id': parameter_set,
                'inventory_ids': [first, second], 'replicate_id': 1,
                'validated_evaluations': validated, 'checks': checks,
                'closed_lifetimes': sum(s.closed for s in sessions),
                'optional_close_hooks_called': sum(s.delegated_close_calls for s in sessions),
                'result_sha256': content_digest(first_result),
            })
    if source_identity(prepared.source) != before:
        raise ValueError('Verification inputs or source changed during acceptance')
    checks = {key: all(case['checks'][key] for case in cases) for key in cases[0]['checks']}
    return {
        'acceptance_schema_version': ACCEPTANCE_REPORT_SCHEMA_VERSION,
        'scope': ACCEPTANCE_SCOPE, 'factory': config['factory'],
        'operating_system': platform.system(), 'runtime': runtime_identity(),
        'probe_case_count': len(cases), 'cases': cases, 'checks': checks,
        'result_sha256': content_digest(cases), **before,
        'limitations': [
            'Repeatability probes cover two selected inventories per strategy and each configured parameter set, using replicate 1.',
            'Cleanup verifies successful lifetime completion and optional close-hook invocation; opaque resource release is the evaluator responsibility.',
            'A factory that fails before returning an evaluator owns cleanup of its partial allocation.',
            'Metric declarations and numerical consistency do not establish empirical scientific validity.',
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='Verify a configured inventory evaluator using representative study inventories.')
    parser.add_argument('study_yaml')
    parser.add_argument('report_json')
    args = parser.parse_args(argv)
    prepared = prepare_verification_study(args.study_yaml)
    from basin_bmp_sim.common.paths import validate_output_paths
    validate_output_paths([args.report_json], prepared.protected)
    report = accept_study(prepared.source)
    write_report(args.report_json, report, protected=prepared.protected)
    print(args.report_json)


if __name__ == '__main__':
    main()
