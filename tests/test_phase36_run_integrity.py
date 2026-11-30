"""Regression coverage for checkpoint invalidation and output safety."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.settings import normalize_config, resolve_config_paths
from basin_bmp_sim.execution import ensemble_checkpoints as checkpoints
from basin_bmp_sim.execution import input_provenance, cli
from basin_bmp_sim.execution.backend_selection import BackendSelection, run_backend_selection
from basin_bmp_sim.execution.output_safety import (
    reserve_native_output, finish_native_output, validate_backend_outputs,
    validate_native_output,
)
from test_phase13_checkpointed_ensembles import _v3
from test_phase12_backend_ensembles import _selection
from test_phase9_independent_bmi_initialization import _mocked_config_inputs


@pytest.mark.parametrize("worker_fails", [False, True])
def test_changed_during_run_cannot_resume_after_restoration(monkeypatch, tmp_path, worker_fails):
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    asset = tmp_path / "input.csv"
    asset.write_text("original")
    (tmp_path / "watershed.yaml").write_text("parcels: input.csv\n")
    selected = _v3(tmp_path, manifest, n=2)
    destination = tmp_path / "result.json"
    destination.write_text("previous result")
    worker = checkpoints._run_one_worker

    def mutate(*args):
        if args[2] == 1:
            asset.write_text("changed")
            if worker_fails:
                raise RuntimeError("worker failed")
        return worker(*args)

    monkeypatch.setattr(checkpoints, "_run_one_worker", mutate)
    with pytest.raises(ValueError, match="changed during ensemble execution"):
        run_backend_selection(selected, destination)
    assert destination.read_text() == "previous result"
    assert (tmp_path / "checkpoints" / ".unverified-run.json").is_file()
    asset.write_text("original")
    _v3(tmp_path, manifest, n=2, resume=True)
    monkeypatch.setattr(checkpoints, "_run_one_worker", lambda *a: pytest.fail("invalid checkpoints reused"))
    with pytest.raises(ValueError, match="unverified or invalid"):
        run_backend_selection(selected, destination)


def test_software_change_rejects_resume(monkeypatch, tmp_path):
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    selected = _v3(tmp_path, manifest, n=1)
    destination = tmp_path / "result.json"
    run_backend_selection(selected, destination)
    original = destination.read_bytes()
    identity = json.loads((tmp_path / "checkpoints" / "run.json").read_text())["run_identity"]
    assert "science/model_context.py" in identity["software_manifest"]["framework_files"]
    assert "numpy" in identity["software_manifest"]["distributions"]
    version = input_provenance.metadata.version
    monkeypatch.setattr(input_provenance.metadata, "version",
                        lambda name: "changed" if name == "numpy" else version(name))
    _v3(tmp_path, manifest, n=1, resume=True)
    with pytest.raises(ValueError, match="fingerprint"):
        run_backend_selection(selected, destination)
    assert destination.read_bytes() == original


@pytest.mark.parametrize("target", ["selection", "startup", "yaml", "asset", "checkpoint"])
def test_backend_destinations_cannot_overwrite_inputs_or_checkpoints(monkeypatch, tmp_path, target):
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    asset = tmp_path / "input.csv"
    asset.write_text("original")
    yaml = tmp_path / "watershed.yaml"
    yaml.write_text("parcels: input.csv\n")
    selected = _v3(tmp_path, manifest, n=1)
    destination = {"selection": selected, "startup": manifest, "yaml": yaml,
                   "asset": asset, "checkpoint": tmp_path / "checkpoints" / "run.json"}[target]
    before = destination.read_bytes() if destination.exists() else None
    monkeypatch.setattr(checkpoints, "_run_one_worker", lambda *a: pytest.fail("worker launched"))
    with pytest.raises(ValueError, match="must not overwrite"):
        run_backend_selection(selected, destination)
    assert (destination.read_bytes() if destination.exists() else None) == before
    assert not (tmp_path / "checkpoints").exists()


def test_cli_validates_all_outputs_before_running(monkeypatch, tmp_path):
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    selected = _selection(tmp_path, manifest, n=1)
    destination = tmp_path / "result.json"
    analysis = tmp_path / "analysis.json"
    analysis.write_text("{}")
    monkeypatch.setattr("sys.argv", ["basin-bmp-sim", "--backend-selection", str(selected),
                        "--coupled-result", str(destination), "--analysis-config", str(analysis),
                        "--analysis-result", str(destination)])
    monkeypatch.setattr(cli, "run_backend_selection", lambda *a: pytest.fail("simulation launched"))
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 1
    assert not destination.exists()


def test_native_run_manifest_and_no_reuse(tmp_path):
    cfg = {"outputs": str(tmp_path / "out")}
    directory = reserve_native_output(cfg, n_scenarios=2)
    assert json.loads((directory / "run_manifest.json").read_text())["status"] == "incomplete"
    (directory / "s1.parquet").write_text("old output")
    finish_native_output(directory, requested=2, completed=1)
    manifest = json.loads((directory / "run_manifest.json").read_text())
    assert manifest["status"] == "partial"
    assert manifest["files"] == ["s1.parquet"]
    with pytest.raises(ValueError, match="not empty"):
        reserve_native_output(cfg, n_scenarios=1)
    assert (directory / "s1.parquet").read_text() == "old output"


def test_native_output_cannot_be_inside_input_directory(tmp_path):
    source = tmp_path / "inputs"
    source.mkdir()
    with pytest.raises(ValueError, match="must not overwrite"):
        validate_native_output({"outputs": source / "out", "parcels": source})
    assert not (source / "out").exists()


@pytest.mark.parametrize("source", ["random_seed: 1\nrandom_seed: 2\n",
                                     "random_seed: 1\nRANDOM_SEED: 2\n",
                                     "parallel:\n  n_jobs: 1\n  N_JOBS: 2\n",
                                     "defaults: &d {n_jobs: 1}\nparallel: {<<: *d, n_jobs: 2}\n"])
def test_duplicate_yaml_keys_rejected(tmp_path, source):
    path = tmp_path / "config.yaml"
    path.write_text(source)
    with pytest.raises(ValueError, match="Duplicate YAML configuration key"):
        read_config(path)


def test_programmatic_normalization_rejects_ambiguous_keys(tmp_path):
    with pytest.raises(ValueError, match="Duplicate configuration key"):
        normalize_config({"random_seed": 1, "RANDOM_SEED": 2})
    with pytest.raises(ValueError, match="Duplicate configuration key"):
        normalize_config({"parallel": {"n_jobs": 1, "N_JOBS": 2}})
    with pytest.raises(ValueError, match="Duplicate configuration key"):
        resolve_config_paths({"manure_loading": {"method": "mass_based", "METHOD": "other"}},
                             tmp_path / "config.yaml")


def test_direct_ensemble_entrypoint_protects_selection_file(monkeypatch, tmp_path):
    from basin_bmp_sim.execution.ensemble_runner import run_backend_ensemble
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    path = _selection(tmp_path, manifest, n=1)
    old = path.read_bytes()
    with pytest.raises(ValueError, match="must not overwrite"):
        run_backend_ensemble(BackendSelection.read(path), path)
    assert path.read_bytes() == old


def test_discoverable_external_source_is_hashed_and_protected(monkeypatch, tmp_path):
    from types import ModuleType
    import sys
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    source = tmp_path / "phase12_toy_plugin.py"
    source.write_text("# version one\n")
    module = ModuleType("phase12_toy_plugin")
    module.__file__ = str(source)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    selection = BackendSelection.read(_v3(tmp_path, manifest, backend="external", n=1))
    first = input_provenance.scientific_software_manifest(selection.external_factory)
    source.write_text("# version two\n")
    second = input_provenance.scientific_software_manifest(selection.external_factory)
    assert first["external_factory_source"]["sha256"] != second["external_factory_source"]["sha256"]
    with pytest.raises(ValueError, match="must not overwrite"):
        validate_backend_outputs(selection, [source])


def test_unverified_interruption_marker_blocks_resume(monkeypatch, tmp_path):
    manifest, _, _, _ = _mocked_config_inputs(monkeypatch, tmp_path, "mixed_budget")
    path = _v3(tmp_path, manifest, n=1)
    result = tmp_path / "result.json"
    run_backend_selection(path, result)
    marker = tmp_path / "checkpoints" / ".unverified-run.json"
    marker.write_text('{}')  # simulate process termination before verification
    _v3(tmp_path, manifest, n=1, resume=True)
    with pytest.raises(ValueError, match="unverified or invalid"):
        run_backend_selection(path, result)
