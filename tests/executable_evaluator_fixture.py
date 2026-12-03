"""Independent file/program evaluator used by the integration tests.

This test integration deliberately imports no framework code. Its calculation
is a toy contract probe, not a scientific model.
"""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


METRICS = [
    {"name": "event_recharge_proxy", "unit": "m3", "spatial_support": "study_area",
     "location_ids": ["basin"], "temporal_support": "one illustrative event",
     "paired_baseline": True},
]


class ExecutableEvaluator:
    metric_specs = METRICS
    rng_policy = "external-program-fixture-seed-v1"

    def __init__(self, parameters, input_files):
        if set(input_files) != {"program"}:
            raise ValueError("Expected one declared external program asset")
        if set(parameters) - {"audit_dir", "fail_inventory"}:
            raise ValueError("Unexpected executable fixture parameter")
        # Tests invoke the actual runner in a fresh interpreter. Loading an
        # independent integration must not pull in a bundled formulation.
        unexpected = sorted(name for name in sys.modules
                            if name.startswith(("basin_bmp_sim.science",
                                                "basin_bmp_sim.interfaces.bmi")))
        if unexpected:
            raise AssertionError(f"Independent execution imported native modules: {unexpected}")
        self.program = Path(input_files["program"]).resolve(strict=True)
        self.audit_dir = Path(parameters["audit_dir"])
        self.audit_dir.mkdir()
        self.fail_inventory = parameters.get("fail_inventory")
        self.directory = TemporaryDirectory(prefix="bmp-external-fixture-")
        self.calls = 0

    def __call__(self, inventory, rng):
        self.calls += 1
        work = Path(self.directory.name) / str(self.calls)
        work.mkdir()
        payload = {
            "inventory": inventory,
            "seed": int(rng.integers(0, 2**32, dtype="uint64")),
            "fail": inventory["realization_id"] == self.fail_inventory,
        }
        request, response = work / "request.json", work / "response.json"
        request.write_text(json.dumps(payload), encoding="utf-8")
        self._audit(f"call_{self.calls}.json", {
            "working_directory": str(work),
            "request": payload,
        })
        completed = subprocess.run(
            [sys.executable, str(self.program), str(request), str(response)],
            cwd=work, capture_output=True, text=True, check=False,
        )
        if completed.returncode:
            raise ValueError(
                f"External program failed with exit code {completed.returncode}: "
                f"{completed.stderr.strip()}"
            )
        return json.loads(response.read_text(encoding="utf-8"))

    def _audit(self, name, value):
        (self.audit_dir / name).write_text(json.dumps(value), encoding="utf-8")

    def close(self):
        root = self.directory.name
        self.directory.cleanup()
        self._audit("closed.json", {"working_directory": root, "calls": self.calls})


def create_evaluator(parameters, input_files):
    return ExecutableEvaluator(parameters, input_files)
