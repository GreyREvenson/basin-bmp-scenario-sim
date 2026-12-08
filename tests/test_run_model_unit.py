"""Regression tests for run model unit."""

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

    def log(self, *args, **kwargs) -> None:
        """Accept a log message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None

    def verbose(self, *args, **kwargs) -> None:
        """Accept a verbose-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None


class DummyModel:
    """Test double implementing Dummy Model."""
    def __init__(self, cfg, data, logger) -> None:
        """Initialize the test double and its stored inputs.

        Parameters
        ----------
        cfg : object
            Model or workflow configuration supplied to the helper.
        data : object
            Synthetic data consumed or modified by the test helper.
        logger : object
            Logger or logger double used to record diagnostic messages.
        """
        self.cfg = cfg
        self.data = data
        self.logger = logger
        self.run_called = False

    def run_all_scenarios(self):
        """Run all scenarios for this regression.

        Returns
        -------
        list
            Response supplied by the fixture for this regression.
        """
        self.run_called = True
        return [{"scenario": 1, "result": "ok"}]


def test_parse_args_parses_required_config(monkeypatch) -> None:
    """Verify parse args parses required config.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", "config.yaml"])

    args = run_model.parse_args()

    assert args.config == "config.yaml"
    assert args.outputs is None
    assert args.seed is None
    assert args.quiet is False


def test_parse_args_parses_optional_overrides(monkeypatch) -> None:
    """Verify parse args parses optional overrides.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    monkeypatch.setattr(
        "sys.argv",
        [
            "basin-bmp-sim",
            "config.yaml",
            "--outputs",
            "custom_outputs",
            "--seed",
            "123",
            "--quiet",
        ],
    )

    args = run_model.parse_args()

    assert args.config == "config.yaml"
    assert args.outputs == "custom_outputs"
    assert args.seed == 123
    assert args.quiet is True


def test_parse_args_version_exits_cleanly(monkeypatch, capsys) -> None:
    """Verify parse args version exits cleanly.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    capsys : pytest.CaptureFixture
        Fixture capturing standard output and standard error.
    """
    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", "--version"])

    with pytest.raises(SystemExit) as excinfo:
        run_model.parse_args()

    assert excinfo.value.code == 0
    captured = capsys.readouterr()
    assert "basin-bmp-sim 0.1.0" in captured.out


def test_main_prints_error_and_exits_on_missing_file(monkeypatch, capsys) -> None:
    """Verify main prints error and exits on missing file.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    capsys : pytest.CaptureFixture
        Fixture capturing standard output and standard error.
    """
    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", "missing.yaml"])
    monkeypatch.setattr(run_model, "read_config", lambda path: (_ for _ in ()).throw(FileNotFoundError("no such file")))

    with pytest.raises(SystemExit) as excinfo:
        run_model.main()

    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert "ERROR: no such file" in captured.out


def test_main_prints_error_and_exits_on_validation_failure(monkeypatch, capsys) -> None:
    """Verify main prints error and exits on validation failure.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    capsys : pytest.CaptureFixture
        Fixture capturing standard output and standard error.
    """
    cfg = {CFG_OUTPUTS: "outputs", CFG_VERBOSE: False}

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", "bad.yaml"])
    monkeypatch.setattr(run_model, "read_config", lambda path: {"raw": "cfg"})
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: cfg)
    monkeypatch.setattr(run_model, "validate_config", lambda normalized: (_ for _ in ()).throw(ValueError("invalid config")))

    with pytest.raises(SystemExit) as excinfo:
        run_model.main()

    assert excinfo.value.code == 1
    captured = capsys.readouterr()
    assert "ERROR: invalid config" in captured.out


def test_main_applies_cli_overrides_creates_outputs_and_runs_pipeline(tmp_path, monkeypatch) -> None:
    """Verify main applies CLI overrides creates outputs and runs pipeline.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    normalized_cfg = {
        CFG_OUTPUTS: str(tmp_path / "from_cfg"),
        CFG_RANDOM_SEED: 111,
        CFG_VERBOSE: True,
    }
    logger = DummyLogger()
    data_obj = {"loaded": "data"}
    calls: dict[str, object] = {}

    def fake_read_config(path):
        """Simulate read config for this regression.

        Parameters
        ----------
        path : pathlib.Path
            Filesystem location read or written by the helper.

        Returns
        -------
        dict
            Fixture mapping containing ``raw``.
        """
        calls["read_config_path"] = path
        return {"raw": "cfg"}

    def fake_normalize_config(raw):
        """Simulate normalize config for this regression.

        Parameters
        ----------
        raw : object
            Raw supplied by the fixture or patched caller.

        Returns
        -------
        dict
            Mapping of the configured fields returned to the caller.
        """
        calls["normalize_input"] = raw
        return dict(normalized_cfg)

    def fake_validate_config(cfg):
        """Simulate validate config for this regression.

        Parameters
        ----------
        cfg : object
            Model or workflow configuration supplied to the helper.
        """
        calls["validated_cfg"] = dict(cfg)

    def fake_make_logger(outputs_dir, *, verbose, console, scenario_id=None):
        """Simulate make logger for this regression.

        Parameters
        ----------
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        verbose : bool
            Whether verbose diagnostic output is requested.
        console : bool
            Whether console logging is requested.
        scenario_id : int or None, optional
            Identifier of the native annual realization. Defaults to ``None``.

        Returns
        -------
        tuple
            Fixture values in the order ``logger``, ``Path(outputs_dir) / 'log.txt'``.
        """
        calls["make_logger"] = {
            "outputs_dir": outputs_dir,
            "verbose": verbose,
            "console": console,
            "scenario_id": scenario_id,
        }
        return logger, Path(outputs_dir) / "log.txt"

    def fake_load_and_validate_all(cfg, logger_arg):
        """Simulate load and validate all for this regression.

        Parameters
        ----------
        cfg : object
            Model or workflow configuration supplied to the helper.
        logger_arg : object
            Logger supplied to the patched callable.

        Returns
        -------
        object
            Constructed or selected ``data_obj`` fixture value.
        """
        calls["load_and_validate_all"] = {
            "cfg": dict(cfg),
            "logger_is_same": logger_arg is logger,
        }
        return data_obj

    class CapturingModel(DummyModel):
        """Test double implementing Capturing Model."""
        def __init__(self, cfg, data, logger_arg) -> None:
            """Initialize the test double and its stored inputs.

            Parameters
            ----------
            cfg : object
                Model or workflow configuration supplied to the helper.
            data : object
                Synthetic data consumed or modified by the test helper.
            logger_arg : object
                Logger supplied to the patched callable.
            """
            super().__init__(cfg, data, logger_arg)
            calls["model_init"] = {
                "cfg": dict(cfg),
                "data": data,
                "logger_is_same": logger_arg is logger,
            }

        def run_all_scenarios(self):
            """Run all scenarios for this regression.

            Returns
            -------
            list
                Response supplied by the fixture for this regression.
            """
            calls["run_all_scenarios_called"] = True
            return [{"scenario": 1, "metric": 42.0}]

    def fake_make_summary_plots(cfg, data, scenario_records, outputs_dir, logger_arg):
        """Simulate make summary plots for this regression.

        Parameters
        ----------
        cfg : object
            Model or workflow configuration supplied to the helper.
        data : object
            Synthetic data consumed or modified by the test helper.
        scenario_records : object
            Scenario records supplied by the fixture or patched caller.
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        logger_arg : object
            Logger supplied to the patched callable.
        """
        calls["make_summary_plots"] = {
            "cfg": dict(cfg),
            "data": data,
            "scenario_records": scenario_records,
            "outputs_dir": outputs_dir,
            "logger_is_same": logger_arg is logger,
        }

    override_outputs = tmp_path / "override_outputs"

    monkeypatch.setattr(
        "sys.argv",
        [
            "basin-bmp-sim",
            str(tmp_path / "config.yaml"),
            "--outputs",
            str(override_outputs),
            "--seed",
            "999",
        ],
    )
    monkeypatch.setattr(run_model, "read_config", fake_read_config)
    monkeypatch.setattr(run_model, "normalize_config", fake_normalize_config)
    monkeypatch.setattr(run_model, "validate_config", fake_validate_config)
    monkeypatch.setattr(run_model, "make_logger", fake_make_logger)
    monkeypatch.setattr(run_model, "load_and_validate_all", fake_load_and_validate_all)
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", CapturingModel)
    monkeypatch.setattr(run_model, "make_summary_plots", fake_make_summary_plots)

    run_model.main()

    assert Path(calls["read_config_path"]) == tmp_path / "config.yaml"
    assert calls["normalize_input"] == {"raw": "cfg"}

    validated_cfg = calls["validated_cfg"]
    assert validated_cfg[CFG_OUTPUTS] == str(override_outputs)
    assert validated_cfg[CFG_RANDOM_SEED] == 999

    logger_call = calls["make_logger"]
    assert logger_call["outputs_dir"] == override_outputs
    assert logger_call["verbose"] is True
    assert logger_call["console"] is True
    assert logger_call["scenario_id"] is None

    assert override_outputs.exists()
    assert override_outputs.is_dir()

    loaded_cfg = calls["load_and_validate_all"]["cfg"]
    assert loaded_cfg[CFG_OUTPUTS] == str(override_outputs)
    assert loaded_cfg[CFG_RANDOM_SEED] == 999
    assert calls["load_and_validate_all"]["logger_is_same"] is True

    model_cfg = calls["model_init"]["cfg"]
    assert model_cfg[CFG_OUTPUTS] == str(override_outputs)
    assert model_cfg[CFG_RANDOM_SEED] == 999
    assert calls["model_init"]["data"] == data_obj
    assert calls["model_init"]["logger_is_same"] is True

    assert calls["run_all_scenarios_called"] is True

    plot_call = calls["make_summary_plots"]
    assert plot_call["cfg"][CFG_OUTPUTS] == str(override_outputs)
    assert plot_call["cfg"][CFG_RANDOM_SEED] == 999
    assert plot_call["data"] == data_obj
    assert plot_call["scenario_records"] == [{"scenario": 1, "metric": 42.0}]
    assert plot_call["outputs_dir"] == override_outputs
    assert plot_call["logger_is_same"] is True

    info_messages = [msg for level, msg in logger.messages if level == "info"]
    assert any("Starting model run" in msg for msg in info_messages)
    assert any(f"Config: {tmp_path / 'config.yaml'}" in msg for msg in info_messages)
    assert any(f"Logging to: {override_outputs / 'log.txt'}" in msg for msg in info_messages)
    assert any("Model run complete" in msg for msg in info_messages)


def test_main_passes_console_false_when_quiet(tmp_path, monkeypatch) -> None:
    """Verify main passes console false when quiet.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    cfg = {
        CFG_OUTPUTS: str(tmp_path / "outputs"),
        CFG_RANDOM_SEED: 123,
        CFG_VERBOSE: False,
    }
    calls: dict[str, object] = {}
    logger = DummyLogger()

    monkeypatch.setattr(
        "sys.argv",
        [
            "basin-bmp-sim",
            str(tmp_path / "config.yaml"),
            "--quiet",
        ],
    )
    monkeypatch.setattr(run_model, "read_config", lambda path: {"raw": True})
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(cfg))
    monkeypatch.setattr(run_model, "validate_config", lambda normalized: None)

    def fake_make_logger(outputs_dir, *, verbose, console, scenario_id=None):
        """Simulate make logger for this regression.

        Parameters
        ----------
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        verbose : bool
            Whether verbose diagnostic output is requested.
        console : bool
            Whether console logging is requested.
        scenario_id : int or None, optional
            Identifier of the native annual realization. Defaults to ``None``.

        Returns
        -------
        tuple
            Fixture values in the order ``logger``, ``Path(outputs_dir) / 'log.txt'``.
        """
        calls["make_logger"] = {
            "outputs_dir": outputs_dir,
            "verbose": verbose,
            "console": console,
            "scenario_id": scenario_id,
        }
        return logger, Path(outputs_dir) / "log.txt"

    monkeypatch.setattr(run_model, "make_logger", fake_make_logger)
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger_arg: {})
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger_arg: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    logger_call = calls["make_logger"]
    assert logger_call["outputs_dir"] == tmp_path / "outputs"
    assert logger_call["verbose"] is False
    assert logger_call["console"] is False
    assert logger_call["scenario_id"] is None


def test_main_uses_config_verbose_flag_for_file_logging_not_quiet_flag(tmp_path, monkeypatch) -> None:
    """Verify main uses config verbose flag for file logging not quiet flag.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    cfg = {
        CFG_OUTPUTS: str(tmp_path / "outputs"),
        CFG_RANDOM_SEED: 5,
        CFG_VERBOSE: True,
    }
    calls: dict[str, object] = {}

    monkeypatch.setattr(
        "sys.argv",
        [
            "basin-bmp-sim",
            str(tmp_path / "config.yaml"),
            "--quiet",
        ],
    )
    monkeypatch.setattr(run_model, "read_config", lambda path: {"raw": True})
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(cfg))
    monkeypatch.setattr(run_model, "validate_config", lambda normalized: None)
    monkeypatch.setattr(run_model, "load_and_validate_all", lambda cfg, logger: {})
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    def fake_make_logger(outputs_dir, *, verbose, console, scenario_id=None):
        """Simulate make logger for this regression.

        Parameters
        ----------
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        verbose : bool
            Whether verbose diagnostic output is requested.
        console : bool
            Whether console logging is requested.
        scenario_id : int or None, optional
            Identifier of the native annual realization. Defaults to ``None``.

        Returns
        -------
        tuple
            Fixture values in the order ``DummyLogger()``, ``Path(outputs_dir) /
            'log.txt'``.
        """
        calls["verbose"] = verbose
        calls["console"] = console
        return DummyLogger(), Path(outputs_dir) / "log.txt"

    monkeypatch.setattr(run_model, "make_logger", fake_make_logger)

    run_model.main()

    assert calls["verbose"] is True
    assert calls["console"] is False


def test_main_without_cli_overrides_uses_config_values(tmp_path, monkeypatch) -> None:
    """Verify main without CLI overrides uses config values.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    cfg = {
        CFG_OUTPUTS: str(tmp_path / "cfg_outputs"),
        CFG_RANDOM_SEED: 321,
        CFG_VERBOSE: False,
    }
    calls: dict[str, object] = {}
    logger = DummyLogger()

    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", str(tmp_path / "config.yaml")])
    monkeypatch.setattr(run_model, "read_config", lambda path: {"raw": "cfg"})
    monkeypatch.setattr(run_model, "normalize_config", lambda raw: dict(cfg))
    monkeypatch.setattr(run_model, "validate_config", lambda normalized: None)

    def fake_make_logger(outputs_dir, *, verbose, console, scenario_id=None):
        """Simulate make logger for this regression.

        Parameters
        ----------
        outputs_dir : pathlib.Path
            Directory receiving the model output tables.
        verbose : bool
            Whether verbose diagnostic output is requested.
        console : bool
            Whether console logging is requested.
        scenario_id : int or None, optional
            Identifier of the native annual realization. Defaults to ``None``.

        Returns
        -------
        tuple
            Fixture values in the order ``logger``, ``Path(outputs_dir) / 'log.txt'``.
        """
        calls["outputs_dir"] = outputs_dir
        return logger, Path(outputs_dir) / "log.txt"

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
        calls["cfg_seen"] = dict(cfg_arg)
        return {}

    monkeypatch.setattr(run_model, "make_logger", fake_make_logger)
    monkeypatch.setattr(run_model, "load_and_validate_all", fake_load_and_validate_all)
    monkeypatch.setattr(run_model, "AnnualEnsembleRunner", lambda cfg, data, logger_arg: SimpleNamespace(run_all_scenarios=lambda: []))
    monkeypatch.setattr(run_model, "make_summary_plots", lambda *args, **kwargs: None)

    run_model.main()

    assert calls["outputs_dir"] == tmp_path / "cfg_outputs"
    assert calls["cfg_seen"][CFG_OUTPUTS] == str(tmp_path / "cfg_outputs")
    assert calls["cfg_seen"][CFG_RANDOM_SEED] == 321