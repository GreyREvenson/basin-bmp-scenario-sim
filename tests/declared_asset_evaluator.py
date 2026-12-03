"""Small evaluator fixture that reads every declared scientific asset."""
from reference_backend.inventory_demo import create_evaluator as _create_demo


def create_evaluator(parameters, input_files):
    # The numerical demo is independent of file contents; these tests exercise
    # the runner's provenance contract when its evaluator reads declared assets.
    for path in input_files.values():
        path.read_bytes()
    return _create_demo(parameters, {})
