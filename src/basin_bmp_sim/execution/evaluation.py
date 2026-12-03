"""Prepare, execute and close a model-neutral inventory evaluator.

Factories receive (parameters, input_files); prepared evaluators receive
(inventory, rng). Model-specific execution stays inside the selected evaluator.
This module owns the unchanged evaluation seed policy and result envelope.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from importlib import import_module
import logging
import re
from typing import Callable

import numpy as np

from basin_bmp_sim.common.validation import integer, text
from basin_bmp_sim.contracts.evaluation import (
    EVALUATION_SCHEMA_VERSION, MetricSpec, metric_specs, validate_evaluator,
    validate_impacts, validate_metric_values,
)
from basin_bmp_sim.domain.inventory import validate_inventory

EVALUATION_SEED_POLICY = "seedsequence-evaluation-domain-id-v1"
_LOGGER = logging.getLogger(__name__)


def load_evaluator_factory(name: str) -> Callable:
    """Load a trusted configured factory after the caller protects its outputs."""
    name = text(name, "factory")
    if not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*", name):
        raise ValueError("factory must be an importable module:callable")
    module, attribute = name.split(":")
    factory = getattr(import_module(module), attribute, None)
    if not callable(factory):
        raise ValueError(f"Evaluator factory is not callable: {name}")
    return factory


@contextmanager
def open_evaluator(factory, parameters, input_files, metrics, *, attributed_impacts=False):
    """Own one prepared evaluator, including cleanup after validation failure.

    Resource-owning evaluators expose close(); plain functions need no artificial
    method. A factory that raises before returning must clean its own partial
    allocation. If execution and cleanup both fail, retain the original failure
    and report cleanup separately. A cleanup failure on success is propagated.
    """
    if not callable(factory):
        raise ValueError("Evaluator factory must be callable")
    evaluator = factory(deepcopy(parameters), input_files.copy())
    close = None
    try:
        close = getattr(evaluator, "close", None)
        if close is not None and not callable(close):
            raise ValueError("Evaluator close must be callable when provided")
        validate_evaluator(evaluator, metrics, attributed_impacts=attributed_impacts)
        yield evaluator
    except BaseException:
        if callable(close):
            try:
                close()
            except BaseException:
                _LOGGER.exception("Evaluator cleanup also failed; preserving the original error")
        raise
    else:
        if close is not None:
            close()


def evaluation_seed(base_seed: int, realization_id: int) -> int:
    """Domain-separated seed, independent of inventory generation and run order."""
    integer(base_seed, "evaluation_base_seed", high=2**64-1)
    integer(realization_id, "realization_id", 1)
    return int(np.random.SeedSequence([0x4556414C, base_seed, realization_id]).generate_state(1, dtype=np.uint64)[0])


def evaluate_inventory(inventory: dict, evaluator: Callable, metrics: tuple[MetricSpec, ...],
                       evaluation_base_seed: int, *, seed_override: int | None = None,
                       attributed_impacts: bool = False) -> dict:
    """Evaluate an isolated inventory copy and validate declared scientific results.

    The evaluator owns matched environmental conditions for paired baseline and
    scenario calculations, and resets mutable scientific state for every call.
    This function does not close a caller-owned prepared evaluator; use
    open_evaluator around its lifetime when it owns resources.
    """
    validate_inventory(inventory)
    metrics = metric_specs(metrics)
    validate_evaluator(evaluator, metrics, attributed_impacts=attributed_impacts)
    integer(evaluation_base_seed, "evaluation_base_seed", high=2**64-1)
    seed = (evaluation_seed(evaluation_base_seed, inventory["realization_id"])
            if seed_override is None else integer(seed_override, "evaluation seed", high=2**64-1))
    if attributed_impacts:
        raw, impacts = evaluator.evaluate_with_impacts(deepcopy(inventory), np.random.default_rng(seed))
    else:
        raw = evaluator(deepcopy(inventory), np.random.default_rng(seed))
    values = validate_metric_values(raw, metrics)
    result = {"schema_version": EVALUATION_SCHEMA_VERSION, "kind": "bmp_inventory_evaluation",
            "realization_id": inventory["realization_id"], "inventory_seed": inventory["seed"],
            "evaluation_seed": seed, "bmp_count": inventory["bmp_count"],
            "total_cost_usd": inventory["total_cost_usd"], "values": values}
    if attributed_impacts:
        result['bmp_impacts'] = validate_impacts(impacts, inventory, metrics, values)
    return result
