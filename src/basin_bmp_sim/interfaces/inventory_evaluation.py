"""Compatibility imports for the inventory evaluator API.

Use contracts.evaluation for scientific declarations/validation and
execution.evaluation for preparation and invocation. These aliases retain the
existing public imports while the implementation has one canonical owner.
Evaluators must now declare metric_specs, including through this old path.
"""
from basin_bmp_sim.contracts.evaluation import (
    EVALUATION_SCHEMA_VERSION, MetricSpec, parse_metrics, validate_evaluator_metrics,
    validate_impacts,
)
from basin_bmp_sim.execution.evaluation import (
    EVALUATION_SEED_POLICY, evaluate_inventory, evaluation_seed,
)

__all__ = [
    "EVALUATION_SCHEMA_VERSION", "EVALUATION_SEED_POLICY", "MetricSpec",
    "evaluate_inventory", "evaluation_seed", "parse_metrics",
    "validate_evaluator_metrics", "validate_impacts",
]
