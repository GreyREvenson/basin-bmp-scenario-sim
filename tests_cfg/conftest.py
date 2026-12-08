"""Test support for optional configured model integration."""

from __future__ import annotations

from pathlib import Path

import pytest


def pytest_addoption(parser) -> None:
    """Register the optional real-model configuration argument.

    Parameters
    ----------
    parser : pytest.Parser
        Pytest argument parser receiving the optional model-config setting.
    """
    parser.addoption(
        "--model-config",
        action="store",
        default=None,
        help="Path to a real model YAML to validate with the optional integration test.",
    )


@pytest.fixture
def model_config_path(request) -> Path:
    """Resolve the optional model YAML selected for integration tests.

    Parameters
    ----------
    request : pytest.FixtureRequest
        Pytest request used to resolve configuration or fixture dependencies.

    Returns
    -------
    pathlib.Path
        Constructed or selected ``path`` fixture value.
    """
    raw = request.config.getoption("--model-config")
    if not raw:
        pytest.skip("Optional integration test requires --model-config PATH_TO_YAML")
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        pytest.fail(f"Configured YAML does not exist: {path}")
    return path
