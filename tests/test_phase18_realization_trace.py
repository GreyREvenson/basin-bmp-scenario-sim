"""Phase 18: actual replay-derived input recording without RNG or science changes."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import pytest

from basin_bmp_sim.analysis.annual.input_sensitivity import write_input_sensitivity
from basin_bmp_sim.analysis.annual.ensemble_statistics import summarize_ensemble
from basin_bmp_sim.analysis.annual.realization_trace import extract_realization_trace
from basin_bmp_sim.analysis.annual.realization_trace import write_realization_trace




def _ensemble(monkeypatch, tmp_path, *, n=4, case="mixed_budget"):
    """Write a selected frozen annual ensemble for trace analysis.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    n : int, optional
        N supplied by the fixture or patched caller. Defaults to ``4``.
    case : str, optional
        Parametrized combination of inputs and expectations. Defaults to
        ``'mixed_budget'``.

    Returns
    -------
    tuple
        Fixture values in the order ``None``, ``source``.
    """
    frozen = Path(__file__).parent / "golden" / f"annual_result_v2_native_{case}.json"
    data = json.loads(frozen.read_bytes())
    if n != data["n_scenarios"]:
        data = summarize_ensemble(data["scenarios"][:n], backend=data["backend"],
                                  base_seed=data["base_seed"],
                                  first_scenario_id=data["first_scenario_id"])
    source = tmp_path / "ensemble.json"
    source.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return None, source


def test_trace_contains_actual_realized_bmp_values_and_is_deterministic(monkeypatch, tmp_path):
    """Verify trace contains actual realized BMP values and is deterministic.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    _, source = _ensemble(monkeypatch, tmp_path)
    original = source.read_bytes()
    a, b = tmp_path / "trace_a.json", tmp_path / "trace_b.json"
    ledger = tmp_path / "ledger.json"
    write_realization_trace(source, a, ledger_file=ledger)
    write_realization_trace(source, b)
    assert a.read_bytes() == b.read_bytes()
    assert source.read_bytes() == original
    data = json.loads(source.read_text())
    trace = json.loads(a.read_text())
    raw = json.loads(ledger.read_text())
    assert len(trace["realizations"]) == len(data["scenarios"]) == 4
    assert all(x["role"] == "realized_diagnostic" for x in trace["features"])
    assert raw["source_ensemble_sha256"] == sha256(original).hexdigest()
    names = [x["name"] for x in trace["features"]]
    for trace_row, original_row, ledger_row in zip(trace["realizations"], data["scenarios"], raw["realizations"]):
        assert trace_row["scenario_id"] == original_row["scenario_id"]
        assert trace_row["worker_seed"] == original_row["worker_seed"]
        assert trace_row["values"][names.index("realized_bmp_count")] == len(original_row["replay_scenario"]["placements"])
        assert ledger_row["placements"] == original_row["replay_scenario"]["placements"]
        assert trace_row["values"][names.index("realized_bmp_design_cost_quantity_sum")] == pytest.approx(
            sum(x["design"]["cost_quantity_ha"] for x in ledger_row["placements"]))
        assert trace_row["values"][names.index("realized_failed_bmp_count")] == sum(
            x["failed"] for x in ledger_row["placements"])


def test_phase17_accepts_automatic_trace(monkeypatch, tmp_path):
    """Verify phase17 accepts automatic trace.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    _, source = _ensemble(monkeypatch, tmp_path, n=4)
    trace = tmp_path / "trace.json"
    write_realization_trace(source, trace)
    domain = json.loads(source.read_text())["index_manifest"]
    targets = tmp_path / "targets.json"
    targets.write_text(json.dumps({"schema_version": 1, "targets": [{
        "name": "TN mass", "pollutant": domain["pollutants"][0],
        "outlet_oid": domain["outlet_oids"][0],
        "minimum_removed_mass_kg": 0.0,
    }]}))
    config = tmp_path / "sensitivity.json"
    config.write_text(json.dumps({"schema_version": 1, "n_bootstrap": 200, "random_seed": 4}))
    output = tmp_path / "sensitivity_output.json"
    write_input_sensitivity(source, trace, targets, config, output)
    assert json.loads(output.read_text())["n_scenarios"] == 4






def test_external_requires_explicit_independent_draw_assertion(monkeypatch, tmp_path):
    """Verify external requires explicit independent draw assertion.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    _, source = _ensemble(monkeypatch, tmp_path, n=2)
    synthetic = json.loads(source.read_text())
    synthetic["backend"] = "external"
    for record in synthetic["scenarios"]:
        record["backend"] = "external"
    with pytest.raises(ValueError, match="confirmation"):
        extract_realization_trace(synthetic, source_sha256="fixture")
    trace, _ = extract_realization_trace(synthetic, source_sha256="fixture",
                                         confirm_external_independence=True)
    assert trace["sampling_design_confirmed"]
    assert "affirmed by analyst" in trace["trace_provenance"]


def test_invalid_and_tampered_inputs_never_replace_existing_trace(monkeypatch, tmp_path):
    """Verify invalid and tampered inputs never replace existing trace.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    _, source = _ensemble(monkeypatch, tmp_path, n=2)
    prior = tmp_path / "existing_trace.json"
    prior.write_bytes(b"prior valid trace")
    original = source.read_bytes()
    for candidate in [source, prior]:
        with pytest.raises(ValueError, match="must not overwrite"):
            write_realization_trace(source, candidate, ledger_file=prior if candidate == source else source)
    assert source.read_bytes() == original
    tampered = json.loads(source.read_text())
    tampered["scenarios"][0]["replay_scenario"]["placements"][0]["cost_usd"] += 0.01
    source.write_text(json.dumps(tampered))
    with pytest.raises(ValueError, match="cost differs"):
        write_realization_trace(source, prior)
    assert prior.read_bytes() == b"prior valid trace"
    tampered["scenarios"][0]["replay_scenario"]["placements"][0]["efficiency_by_pollutant"][0].popitem()
    source.write_text(json.dumps(tampered))
    with pytest.raises(ValueError):
        write_realization_trace(source, prior)
    assert prior.read_bytes() == b"prior valid trace"


def test_offline_trace_cli_preserves_historical_ensemble(monkeypatch, tmp_path):
    """Verify offline trace CLI preserves historical ensemble.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    _, source = _ensemble(monkeypatch, tmp_path, n=3)
    original = source.read_bytes()
    trace, ledger = tmp_path / "trace.json", tmp_path / "ledger.json"
    completed = subprocess.run([
        sys.executable, "-m", "basin_bmp_sim.analysis.annual.realization_trace",
        str(source), str(trace), "--ledger", str(ledger),
    ], cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=25)
    assert completed.returncode == 0, completed.stderr
    assert source.read_bytes() == original
    assert trace.is_file() and ledger.is_file()
