"""Strict validation primitives for model-independent exchange records."""
from __future__ import annotations

import math
from numbers import Real

import numpy as np


def fields(value, required, optional, label):
    if not isinstance(value, dict) or set(required) - value.keys() or value.keys() - set(required) - set(optional):
        raise ValueError(f"{label}: missing or unknown fields; required={sorted(required)}, optional={sorted(optional)}")
    return value


def integer(value, label, low=0, high=None):
    if type(value) is not int or value < low or (high is not None and value > high):
        raise ValueError(f"{label}: invalid integer")
    return value


def text(value, label):
    if not isinstance(value, str) or not value or value != value.strip() or not value.strip():
        raise ValueError(f"{label}: expected nonempty string without surrounding whitespace")
    return value


def finite(value, label, *, nonnegative=False):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{label}: expected finite numeric value")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValueError(f"{label}: expected finite numeric value") from exc
    if not math.isfinite(result) or (nonnegative and result < 0):
        raise ValueError(f"{label}: expected finite {'nonnegative ' if nonnegative else ''}numeric value")
    return result


def list_value(value, label, *, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        raise ValueError(f"{label}: expected {'nonempty ' if nonempty else ''}list")
    return value
