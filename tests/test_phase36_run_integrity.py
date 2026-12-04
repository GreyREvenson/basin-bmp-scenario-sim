"""Native output safety and primary streaming provenance regressions."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from types import ModuleType

import pytest
import yaml

from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.config.annual.settings import normalize_config, resolve_config_paths
import basin_bmp_sim.common.provenance as provenance
from basin_bmp_sim.execution import stream_inventory as runner, stream_workers
from basin_bmp_sim.execution.output_safety import (
    reserve_native_output, finish_native_output, validate_native_output,
)
from test_streaming_ensemble import _write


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


@pytest.mark.parametrize("worker_fails", [False, True])
def test_changed_asset_cannot_resume_after_restoration(monkeypatch, tmp_path, worker_fails):
    source, evaluation, cfg = _write(tmp_path)
    asset = tmp_path / "input.csv"
    asset.write_text("original", encoding="utf-8")
    cfg["factory"] = "declared_asset_evaluator:create_evaluator"
    cfg["input_files"] = {"asset": asset.name}
    evaluation.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    output = tmp_path / "stream"
    original = stream_workers.InventoryWorker.evaluate

    def mutate(self, realization_id):
        result = original(self, realization_id)
        if realization_id == 2:
            asset.write_text("changed", encoding="utf-8")
            if worker_fails:
                raise RuntimeError("worker failed")
        return result

    monkeypatch.setattr(stream_workers.InventoryWorker, "evaluate", mutate)
    expected = RuntimeError if worker_fails else ValueError
    with pytest.raises(expected, match="worker failed|inputs changed"):
        runner.stream_ensemble(source, evaluation, output, batch_size=1)
    assert not (output / "run_manifest.json").exists()
    assert not (output / "summary.json").exists()
    with closing(sqlite3.connect(output / "stream.sqlite")) as database:
        progress, status = database.execute("SELECT next_index,status FROM checkpoint").fetchone()
        assert (progress, status) == (1, "invalid")
        assert database.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0] == 1
    asset.write_text("original", encoding="utf-8")
    monkeypatch.setattr(stream_workers.InventoryWorker, "evaluate", lambda *args: pytest.fail("invalid checkpoint reused"))
    with pytest.raises(ValueError, match="invalidated"):
        runner.stream_ensemble(source, evaluation, output, resume=True)


@pytest.mark.parametrize(("hash_number", "committed"), [
    pytest.param(1, 0, id="before-batch"),
    pytest.param(2, 0, id="after-batch"),
    pytest.param(3, 7, id="before-publication"),
])
def test_interrupt_during_provenance_check_can_resume(tmp_path, monkeypatch, hash_number, committed):
    source, evaluation, _ = _write(tmp_path)
    output = tmp_path / "stream"
    checkpoint = output / "stream.sqlite"
    file_hash = runner._file_content_sha256
    checks = 0

    def interrupted_hash(path):
        nonlocal checks
        if path == source and checkpoint.exists():
            checks += 1
            if checks == hash_number:
                raise KeyboardInterrupt("interrupted while hashing unchanged input")
        return file_hash(path)

    with monkeypatch.context() as patch:
        patch.setattr(runner, "_file_content_sha256", interrupted_hash)
        with pytest.raises(KeyboardInterrupt, match="while hashing"):
            runner.stream_ensemble(source, evaluation, output, batch_size=7, retention="detailed")
    assert not (output / "summary.json").exists()
    assert not (output / "run_manifest.json").exists()
    with closing(sqlite3.connect(checkpoint)) as db:
        progress, status, state = db.execute("SELECT next_index,status,state FROM checkpoint").fetchone()
        assert (progress, status) == (committed, "running")
        assert json.loads(state)["n"] == committed
        assert db.execute("SELECT COUNT(*) FROM inventories").fetchone() == (committed,)
        assert db.execute("SELECT COUNT(*) FROM evaluations").fetchone() == (committed,)

    manifest = runner.stream_ensemble(source, evaluation, output, resume=True, retention="detailed")
    restored = json.loads(manifest.read_bytes())
    assert restored["completed_inventories"] == restored["completed_evaluations"] == 7


def test_software_change_rejects_stream_resume(monkeypatch, tmp_path):
    source, evaluation, _ = _write(tmp_path)
    output = tmp_path / "stream"
    manifest = runner.stream_ensemble(source, evaluation, output)
    original = manifest.read_bytes()
    identity = json.loads(original)["provenance"]["software"]
    assert "science/annual/context.py" in identity["framework_files"]
    assert "numpy" in identity["distributions"]
    version = provenance.metadata.version
    monkeypatch.setattr(provenance.metadata, "version",
                        lambda name: "changed" if name == "numpy" else version(name))
    monkeypatch.setattr(stream_workers.InventoryWorker, "evaluate", lambda *args: pytest.fail("worker launched"))
    with pytest.raises(ValueError, match="run inputs differ"):
        runner.stream_ensemble(source, evaluation, output, resume=True)
    assert manifest.read_bytes() == original


@pytest.mark.parametrize("target", ["strategy", "evaluation", "asset", "asset_parent", "existing_run"])
def test_stream_output_cannot_overwrite_inputs_or_existing_run(monkeypatch, tmp_path, target):
    source, evaluation, cfg = _write(tmp_path)
    input_dir = tmp_path / "inputs"
    input_dir.mkdir()
    asset = input_dir / "input.csv"
    asset.write_text("original", encoding="utf-8")
    cfg["input_files"] = {"asset": str(asset)}
    evaluation.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    existing = tmp_path / "existing"
    existing.mkdir()
    checkpoint = existing / "stream.sqlite"
    checkpoint.write_bytes(b"previous run")
    destination = {"strategy": source, "evaluation": evaluation, "asset": asset,
                   "asset_parent": input_dir, "existing_run": existing}[target]
    before = {p: p.read_bytes() for p in (source, evaluation, asset, checkpoint)}
    monkeypatch.setattr(stream_workers.InventoryWorker, "evaluate", lambda *args: pytest.fail("worker launched"))
    with pytest.raises(ValueError, match="must not overwrite|must be new or empty"):
        runner.stream_ensemble(source, evaluation, destination)
    assert {p: p.read_bytes() for p in before} == before


def test_discoverable_evaluator_source_is_hashed_and_protected(monkeypatch, tmp_path):
    source, evaluation, cfg = _write(tmp_path)
    module_path = tmp_path / "local_evaluator.py"
    module_path.write_text("# version one\n", encoding="utf-8")
    module = ModuleType("local_evaluator")
    module.__file__ = str(module_path)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    factory = "local_evaluator:create_evaluator"
    first = provenance.scientific_software_manifest(factory)
    module_path.write_text("# version two\n", encoding="utf-8")
    second = provenance.scientific_software_manifest(factory)
    assert first["external_factory_source"]["sha256"] != second["external_factory_source"]["sha256"]
    cfg["factory"] = factory
    evaluation.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    monkeypatch.setattr(stream_workers, "load_evaluator_factory", lambda *args: pytest.fail("factory loaded"))
    with pytest.raises(ValueError, match="must not overwrite"):
        runner.stream_ensemble(source, evaluation, module_path)
    assert module_path.read_text(encoding="utf-8") == "# version two\n"
