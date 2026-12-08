"""Exercise a file/program integration through the public evaluation runner."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
import yaml

from basin_bmp_sim.execution.generate_inventory import generate_inventories
from executable_evaluator_fixture import METRICS


ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "tests/fixtures/evaluator_external_program.py"


def _read(path):
    """Read a JSON result or manifest from the test output directory.

    Parameters
    ----------
    path : pathlib.Path
        Filesystem location read or written by the helper.

    Returns
    -------
    object
        Result of the fixture call to ``json.loads``.
    """
    return json.loads(path.read_text(encoding="utf-8"))


def _prepare(tmp_path):
    """Generate the physical inventory files used by an external evaluator.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.

    Returns
    -------
    object
        Constructed or selected ``inventories`` fixture value.
    """
    strategy = {
        "schema_version": 1, "base_seed": 12, "n_realizations": 2,
        "max_placements": 1, "practices": [{"cps": 340, "weight": 1}],
        "parcels": [
            {"pid": "field", "area_ha": 2, "perim_m": 400, "weight": 1,
             "eligible_cps": [340]},
        ],
    }
    source = tmp_path / "strategy.yaml"
    source.write_text(yaml.safe_dump(strategy), encoding="utf-8")
    inventories = tmp_path / "inventories"
    generate_inventories(source, inventories)
    return inventories


def _run(tmp_path, inventories, name, *, fail_inventory=None):
    """Execute the configured synthetic model or evaluator test case.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    inventories : object
        Inventory records or completed inventory outputs used by the test.
    name : str
        Name used to identify the fixture, table or output in this test.
    fail_inventory : object, optional
        Fail inventory supplied by the fixture or patched caller. Defaults to
        ``None``.

    Returns
    -------
    tuple
        Fixture values in the order ``completed``, ``output``, ``audit``.
    """
    audit = tmp_path / f"{name}_audit"
    output = tmp_path / name
    config = {
        "schema_version": 1, "evaluation_base_seed": 51,
        "factory": "executable_evaluator_fixture:create_evaluator",
        "parameters": {"audit_dir": str(audit)},
        "input_files": {"program": str(PROGRAM)}, "metrics": METRICS,
    }
    if fail_inventory is not None:
        config["parameters"]["fail_inventory"] = fail_inventory
    source = tmp_path / f"{name}.yaml"
    source.write_text(yaml.safe_dump(config), encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT / "src"), str(ROOT / "tests"), env.get("PYTHONPATH", "")]
    )
    completed = subprocess.run(
        [sys.executable, "-m", "basin_bmp_sim.execution.evaluate_inventory",
         str(source), str(inventories), str(output)],
        env=env, cwd=tmp_path, capture_output=True, text=True, check=False,
    )
    return completed, output, audit


def test_external_program_contract_isolation_and_cleanup(tmp_path):
    """Verify external program contract isolation and cleanup.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    inventories = _prepare(tmp_path)
    first, output, audit = _run(tmp_path, inventories, "first")
    assert first.returncode == 0, first.stdout + first.stderr
    manifest = _read(output / "run_manifest.json")
    assert manifest["status"] == "complete"
    assert manifest["evaluator_rng_policy"] == "external-program-fixture-seed-v1"
    assert manifest["input_files"]["program"][0]["path"] == str(PROGRAM.resolve())
    assert manifest["software"]["external_factory_source"]["sha256"]

    workdirs = []
    for i in (1, 2):
        call = _read(audit / f"call_{i}.json")
        workdirs.append(call["working_directory"])
        request = call["request"]
        assert request["inventory"] == _read(inventories / f"inventory_{i}.json")
        amount = sum(t["fraction"] for p in request["inventory"]["placements"]
                     for t in p["design"]["treated"]) + request["seed"] % 7
        result = _read(output / f"evaluation_{i}.json")
        assert result["values"]["event_recharge_proxy"]["basin"] == {
            "baseline": 100.0, "scenario": 100.0 + amount,
            "change": pytest.approx(amount),
        }
    assert len(set(workdirs)) == 2
    assert all(not Path(path).exists() for path in workdirs)
    closed = _read(audit / "closed.json")
    assert closed["calls"] == 2
    assert not Path(closed["working_directory"]).exists()

    second, repeated, _ = _run(tmp_path, inventories, "repeat")
    assert second.returncode == 0, second.stdout + second.stderr
    for i in (1, 2):
        assert (output / f"evaluation_{i}.json").read_bytes() == (
            repeated / f"evaluation_{i}.json"
        ).read_bytes()


def test_external_program_failure_closes_and_leaves_incomplete_run(tmp_path):
    """Verify external program failure closes and leaves incomplete run.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    inventories = _prepare(tmp_path)
    completed, output, audit = _run(
        tmp_path, inventories, "failure", fail_inventory=2
    )
    assert completed.returncode != 0
    assert "External program failed with exit code 7" in completed.stderr
    assert "deliberate external fixture failure" in completed.stderr
    assert _read(output / "run_manifest.json")["status"] == "incomplete"
    assert not (output / "summary.json").exists()
    closed = _read(audit / "closed.json")
    assert closed["calls"] == 2
    assert not Path(closed["working_directory"]).exists()
