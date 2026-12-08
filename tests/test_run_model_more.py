"""Regression tests for run model more."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from basin_bmp_sim.execution import cli as run_model
from basin_bmp_sim.config.keys import CFG_OUTPUTS, CFG_RANDOM_SEED, CFG_VERBOSE


class DummyLogger:
    """Test double implementing Dummy Logger."""
    def __init__(self) -> None:
        """Initialize the test double and its stored inputs."""
        self.messages: list[tuple[str, str]] = []

    def info(self, message: str) -> None:
        """Accept a info-level message in the test logger.

        Parameters
        ----------
        message : str
            Diagnostic message or expected error text for the test case.
        """
        self.messages.append(("info", str(message)))

    def warning(self, message: str) -> None:
        """Accept a warning-level message in the test logger.

        Parameters
        ----------
        message : str
            Diagnostic message or expected error text for the test case.
        """
        self.messages.append(("warning", str(message)))

    def log(self, *args, **kwargs):
        """Accept a log message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None

    def verbose(self, *args, **kwargs):
        """Accept a verbose-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None


def test_main_uses_config_path_as_path_object_in_read_config(tmp_path, monkeypatch) -> None:
    """Verify main uses config path as path object in read config.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    seen: dict[str, object] = {}
    logger = DummyLogger()

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", str(tmp_path / "config.yaml")])

    def fake_read_config(path):
        """Simulate read config for this regression.

        Parameters
        ----------
        path : pathlib.Path
            Filesystem location read or written by the helper.

        Returns
        -------
        dict
            Synthetic field values used by the regression.
        """
        seen["path"] = path
        return {CFG_OUTPUTS: str(tmp_path / "out"), CFG_VERBOSE: False, CFG_RANDOM_SEED: 1}

    monkeypatch.setattr(run_model, "read_config", fake_read_config)
    monkeypatch.setattr(run_model, "normalize_config", lambda cfg: dict(cfg))
    monkeypatch.setattr(run_model, "validate_config", lambda cfg: None)
    monkeypatch.setattr(
        run_model,
        "make_logger",
        lambda outputs_dir, *, verbose, console: (logger, Path(outputs_dir) / "log.txt"),
    )
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger: {})
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    assert seen["path"] == tmp_path / "config.yaml"


def test_main_passes_outputs_dir_path_to_make_summary_plots(tmp_path, monkeypatch) -> None:
    """Verify main passes outputs dir path to make summary plots.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    logger = DummyLogger()
    seen: dict[str, object] = {}

    cfg = {
        CFG_OUTPUTS: str(tmp_path / "outputs"),
        CFG_RANDOM_SEED: 7,
        CFG_VERBOSE: False,
    }

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", str(tmp_path / "config.yaml")])
    monkeypatch.setattr(run_model, "read_config", lambda path: dict(cfg))
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(raw))
    monkeypatch.setattr(run_model, "validate_config", lambda cfg: None)
    monkeypatch.setattr(
        run_model,
        "make_logger",
        lambda outputs_dir, *, verbose, console: (logger, Path(outputs_dir) / "log.txt"),
    )
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger: {"data": True})
    monkeypatch.setattr(
        run_model,
        "AnnualEnsembleRunner",
        lambda cfg, data, logger: SimpleNamespace(run_all_scenarios=lambda: [{"scenario": 1}]),
    )

    def fake_make_summary_plots(cfg_arg, data_arg, scenario_records, outputs_dir, logger_arg):
        """Simulate make summary plots for this regression.

        Parameters
        ----------
        cfg_arg : object
            Configuration passed to the patched workflow.
        data_arg : object
            Data arg supplied by the fixture or patched caller.
        scenario_records : object
            Scenario records supplied by the fixture or patched caller.
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        logger_arg : object
            Logger supplied to the patched callable.
        """
        seen["cfg"] = cfg_arg
        seen["data"] = data_arg
        seen["scenario_records"] = scenario_records
        seen["outputs_dir"] = outputs_dir
        seen["logger_same"] = logger_arg is logger

    monkeypatch.setattr(run_model, "make_summary_plots", fake_make_summary_plots)

    run_model.main()

    assert seen["scenario_records"] == [{"scenario": 1}]
    assert seen["data"] == {"data": True}
    assert seen["outputs_dir"] == tmp_path / "outputs"
    assert seen["logger_same"] is True


def test_main_creates_outputs_directory_before_logger_setup(tmp_path, monkeypatch) -> None:
    """Verify main creates outputs directory before logger setup.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    logger = DummyLogger()
    outputs_dir = tmp_path / "nested" / "outputs"
    seen: dict[str, object] = {}

    cfg = {
        CFG_OUTPUTS: str(outputs_dir),
        CFG_RANDOM_SEED: 7,
        CFG_VERBOSE: False,
    }

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", str(tmp_path / "config.yaml")])
    monkeypatch.setattr(run_model, "read_config", lambda path: dict(cfg))
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(raw))
    monkeypatch.setattr(run_model, "validate_config", lambda cfg: None)

    def fake_make_logger(outputs_dir_arg, *, verbose, console):
        """Simulate make logger for this regression.

        Parameters
        ----------
        outputs_dir_arg : object
            Outputs dir arg supplied by the fixture or patched caller.
        verbose : bool
            Whether verbose diagnostic output is requested.
        console : bool
            Whether console logging is requested.

        Returns
        -------
        tuple
            Ordered fixture values assembled for the regression.
        """
        seen["dir_exists_when_logger_called"] = Path(outputs_dir_arg).exists()
        return logger, Path(outputs_dir_arg) / "log.txt"

    monkeypatch.setattr(run_model, "make_logger", fake_make_logger)
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger: {})
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    assert outputs_dir.exists()
    assert seen["dir_exists_when_logger_called"] is True


def test_main_logs_config_and_completion_messages(tmp_path, monkeypatch) -> None:
    """Verify main logs config and completion messages.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    logger = DummyLogger()
    cfg = {
        CFG_OUTPUTS: str(tmp_path / "outputs"),
        CFG_RANDOM_SEED: 7,
        CFG_VERBOSE: True,
    }

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", str(tmp_path / "config.yaml")])
    monkeypatch.setattr(run_model, "read_config", lambda path: dict(cfg))
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(raw))
    monkeypatch.setattr(run_model, "validate_config", lambda cfg: None)
    monkeypatch.setattr(
        run_model,
        "make_logger",
        lambda outputs_dir, *, verbose, console: (logger, Path(outputs_dir) / "log.txt"),
    )
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger: {})
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    info_messages = [msg for level, msg in logger.messages if level == "info"]
    assert any("Starting model run" in msg for msg in info_messages)
    assert any("Config:" in msg for msg in info_messages)
    assert any("Logging to:" in msg for msg in info_messages)
    assert any("Model run complete" in msg for msg in info_messages)


def test_main_preserves_cli_seed_override_into_model_cfg(tmp_path, monkeypatch) -> None:
    """Verify main preserves CLI seed override into model cfg.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    logger = DummyLogger()
    seen: dict[str, object] = {}

    cfg = {
        CFG_OUTPUTS: str(tmp_path / "outputs"),
        CFG_RANDOM_SEED: 111,
        CFG_VERBOSE: False,
    }

    monkeypatch.setattr(
        "sys.argv",
        ["basin-bmp-sim", str(tmp_path / "config.yaml"), "--seed", "999"],
    )
    monkeypatch.setattr(run_model, "read_config", lambda path: dict(cfg))
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(raw))
    monkeypatch.setattr(run_model, "validate_config", lambda cfg: None)
    monkeypatch.setattr(
        run_model,
        "make_logger",
        lambda outputs_dir, *, verbose, console: (logger, Path(outputs_dir) / "log.txt"),
    )

    def fake_load_and_validate_all(cfg_arg, logger_arg):
        """Simulate load and validate all for this regression.

        Parameters
        ----------
        cfg_arg : object
            Configuration passed to the patched workflow.
        logger_arg : object
            Logger supplied to the patched callable.

        Returns
        -------
        dict
            Synthetic field values used by the regression.
        """
        seen["cfg_after_overrides"] = dict(cfg_arg)
        return {}

    monkeypatch.setattr(run_model, "load_and_validate_all", fake_load_and_validate_all)
    monkeypatch.setattr(
        run_model,
        "AnnualEnsembleRunner",
        lambda cfg_arg, data, logger_arg: SimpleNamespace(run_all_scenarios=lambda: []),
    )
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    assert seen["cfg_after_overrides"][CFG_RANDOM_SEED] == 999