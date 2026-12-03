"""Verification terminology changes retain strict versioned evidence checks."""
from __future__ import annotations

import sys

import pytest

from basin_bmp_sim.verification import local_verification, release_gate
from test_phase24_release_readiness import _acceptance, _portability, _write
from test_phase26_local_verification import _fake_checks, _selection


@pytest.mark.parametrize("kind", ["acceptance", "portability"])
@pytest.mark.parametrize("version", [1, 2, 3, 4.0, True, None])
def test_old_or_noninteger_report_versions_require_fresh_verification(tmp_path, kind, version):
    report = _acceptance() if kind == "acceptance" else _portability("Linux")
    # Matching current scope and source identities cannot upgrade old evidence.
    report[f"{kind}_schema_version"] = version
    path = _write(tmp_path, "historical.json", report)
    original = path.read_bytes()
    with pytest.raises(ValueError, match="Regenerate verification evidence"):
        release_gate.evaluate_release_gate(**{kind if kind == "acceptance" else "linux": path})
    assert path.read_bytes() == original


@pytest.mark.parametrize("kind", ["acceptance", "portability"])
def test_new_version_cannot_relabel_old_scope_without_rerunning_checks(tmp_path, kind):
    report = _acceptance() if kind == "acceptance" else _portability("Linux")
    report["scope"] = (
        "project_annual_bmi_black_box_not_csdms_certification" if kind == "acceptance"
        else "project_annual_bmi_serial_parallel_spawn_and_resume_not_csdms_certification"
    )
    with pytest.raises(ValueError, match="schema or scope is incompatible"):
        release_gate.evaluate_release_gate(**{
            kind if kind == "acceptance" else "linux": _write(tmp_path, "old_scope.json", report)
        })


@pytest.mark.parametrize("official", [True, False])
def test_local_run_rejects_old_other_platform_evidence_before_publication(tmp_path, monkeypatch, official):
    selection = _selection(tmp_path)
    _fake_checks(monkeypatch)
    directory = tmp_path / "evidence"
    directory.mkdir()
    acceptance = directory / "acceptance.json"
    linux = directory / "linux.json"
    acceptance.write_bytes(b"previous acceptance")
    linux.write_bytes(b"previous linux evidence")
    old = _portability("Windows")
    old["portability_schema_version"] = 3
    windows = _write(directory, "windows.json", old)
    before = {path: path.read_bytes() for path in (acceptance, linux, windows)}
    with pytest.raises(ValueError, match="Regenerate verification evidence"):
        local_verification.run_local_verification(
            selection, directory, require_bmipy=official, additional_files=("asset.json",),
        )
    assert {path: path.read_bytes() for path in before} == before


def test_old_evidence_cli_cannot_replace_previous_review(tmp_path, monkeypatch):
    old = _acceptance()
    old["acceptance_schema_version"] = 3
    source = _write(tmp_path, "old_acceptance.json", old)
    destination = tmp_path / "review.json"
    destination.write_bytes(b"previous review")
    monkeypatch.setattr(sys, "argv", [
        "release_gate", "--acceptance", str(source), "--report", str(destination),
    ])
    with pytest.raises(ValueError, match="basin_bmp_sim.verification.local_verification"):
        release_gate.main()
    assert destination.read_bytes() == b"previous review"
