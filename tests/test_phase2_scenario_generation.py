"""Phase 2 golden outputs and exact replay of completed BMP realizations.

The extended golden was captured from the untouched dev_arch_refac (1).zip,
not from the phase 2 implementation. It verifies cost-constrained selection,
multi-practice responses, statistical mode and mass-based AFO recovery.
"""
from __future__ import annotations

from basin_bmp_sim.execution.annual.context import AnnualPlacementContext
import json
import math
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import basin_bmp_sim.execution.annual.runner as model
from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord
from annual_input_fixtures import native_inputs
from test_architecture_result_equivalence import _compare_values
from test_plet_end_to_end_regression import _shared_payload, _single_mass_afo_payload, _config

GOLDEN = json.loads(
    (Path(__file__).parent / "golden/pre_phase2_seeded_extended_results.json").read_text()
)


def _normalize(v):
    """Convert output scalars to stable JSON-comparable values.

    Parameters
    ----------
    v : object
        V supplied by the fixture or patched caller.

    Returns
    -------
    object
        Response supplied by the fixture for this regression.
    """
    if v is None or v is pd.NA:
        return None
    if isinstance(v, (float, np.floating)):
        return float(v) if math.isfinite(float(v)) else None
    if isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_)):
        return int(v)
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    return str(v)


def _case(case: str, output: Path):
    """Prepare a selected annual golden case and its reproducible seed.

    Parameters
    ----------
    case : str
        Parametrized combination of inputs and expectations.
    output : pathlib.Path
        Path used for the output fixture or test output.

    Returns
    -------
    tuple
        Fixture values in the order ``base``, ``cfg``, ``seed``.
    """
    cfg = _config(output)
    if case == "mixed_budget":
        base = _shared_payload()
        base["bmp_cps"] = [340, 412, 656]
        base["bmp_selection_probs"] = np.array([1 / 3] * 3)
        for cps in (412, 656):
            base["bmp_efficiency_stats"][cps] = base["bmp_efficiency_stats"][340]
        base["data"]["bmp_cost"] = pd.DataFrame([
            {"cps": 340, "cost_component": "install", "unit": "usd/project", "mean": 60., "min": 40., "max": 80.},
            {"cps": 340, "cost_component": "maintenance", "unit": "usd/project", "value": 10.},
            {"cps": 412, "cost_component": "install", "unit": "usd/project", "value": 70.},
            {"cps": 656, "cost_component": "install", "unit": "usd/project", "value": 80.},
        ])
        cfg.update(bmp_limit_n=10, bmp_limit_usd=175.0, bmp_fail_rate=0.4)
        seed = 12345
    elif case == "afo_recovery":
        base = _single_mass_afo_payload(statistical=False)
        base["afo_inputs"]["management"][0]["collection_fraction"] = 0.5
        base["afo_inputs"]["feedlot_manure_effects"] = [
            {"afo_id": "demo", "cps": 340, "additional_collection_fraction": 0.5}
        ]
        seed = 1234
    elif case == "statistical_multi":
        base = _shared_payload()
        base.update(
            load_generation_mode="statistical",
            pollutant_load_rate_is_aggregate=True,
            pollutant_load_rate_pathway_fractions={"surface": 0.6, "subsurface": 0.4},
            pollutant_load_rate_stats=[[{"value": 12.5}, {"value": 3.8}, {"value": 60.0}]],
        )
        base["bmp_cps"] = [340, 412, 656]
        base["bmp_selection_probs"] = np.array([1 / 3] * 3)
        for cps in (412, 656):
            base["bmp_efficiency_stats"][cps] = base["bmp_efficiency_stats"][340]
        base["data"]["bmp_cost"] = pd.DataFrame([
            {"cps": 340, "unit": "usd/project", "value": 20.0},
            {"cps": 412, "unit": "usd/project", "value": 21.0},
            {"cps": 656, "unit": "usd/project", "value": 22.0},
        ])
        cfg["bmp_limit_n"] = 3
        seed = 456
    else:
        raise AssertionError(case)
    return base, cfg, seed


def _capture(monkeypatch, output: Path, case: str, scenario: AnnualReplayRecord | None = None):
    """Run a golden annual case while capturing its output tables.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    output : pathlib.Path
        Path used for the output fixture or test output.
    case : str
        Parametrized combination of inputs and expectations.
    scenario : AnnualReplayRecord | None, optional
        Scenario supplied by the fixture or patched caller. Defaults to ``None``.

    Returns
    -------
    tuple
        Ordered fixture values assembled for the regression.
    """
    payload, cfg, seed = _case(case, output)
    written = {}

    def record(df, path, *, logger):
        """Capture an output table for later regression assertions.

        Parameters
        ----------
        df : pandas.DataFrame
            Tabular fixture supplied to the transformation or validator.
        path : pathlib.Path
            Filesystem location read or written by the helper.
        logger : object
            Logger or logger double used to record diagnostic messages.
        """
        written[f"{path.parent.name}/{path.name}"] = {
            str(col): [_normalize(v) for v in df[col].tolist()] for col in df.columns
        }

    with monkeypatch.context() as scope:
        scope.setattr("basin_bmp_sim.common.io._write_parquet_atomic", record)
        trajectory = model._run_one_scenario(
            native_inputs(payload), cfg, 0, seed, output, scenario_definition=scenario
        )
    results = {
        "tables": written,
        "trajectory": {
            "|".join(str(x) for x in key): [[_normalize(v) for v in rec] for rec in rows]
            for key, rows in trajectory.items()
        },
    }
    return results, AnnualReplayRecord.load(output / "scenario_definitions/s1.json")


@pytest.mark.parametrize("case", sorted(GOLDEN))
def test_phase2_matches_unmodified_branch_and_replays(case, tmp_path, monkeypatch):
    """Verify phase2 matches unmodified branch and replays.

    Parameters
    ----------
    case : object
        Parametrized combination of inputs and expectations.
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    generated, realization = _capture(monkeypatch, tmp_path / "generated", case)
    _compare_values(GOLDEN[case], generated)
    assert len(realization.placements) == len(generated["tables"]["bmps/s1.parquet"]["cps"])
    assert realization == AnnualReplayRecord.from_dict(realization.to_dict())

    # Replay must not redraw selection, design, efficiency/failure or cost.
    from basin_bmp_sim.execution.annual import generation as generator_module
    with monkeypatch.context() as scope:
        scope.setattr(generator_module.AnnualPlacementGenerator, "next_placement",
                      lambda *args: (_ for _ in ()).throw(AssertionError("resampled placement")))
        scope.setattr(generator_module, "sample_bmp_design",
                      lambda *args: (_ for _ in ()).throw(AssertionError("resampled design")))
        scope.setattr(generator_module, "sample_bmp_response",
                      lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("resampled response")))
        scope.setattr(AnnualPlacementContext, "_get_bmp_cost",
                      lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("resampled cost")))
        replayed, replay_record = _capture(scope, tmp_path / "replayed", case, realization)
    _compare_values(generated, replayed)
    assert realization == replay_record


def test_replay_rejects_wrong_seed_and_domain(tmp_path, monkeypatch):
    """Verify replay rejects wrong seed and domain.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    _, realization = _capture(monkeypatch, tmp_path / "generated", "mixed_budget")
    import logging
    payload, cfg, seed = _case("mixed_budget", tmp_path / "another")
    inputs = native_inputs(payload)
    ctx = AnnualPlacementContext(cfg, inputs.science, inputs.placement, logging.getLogger("replay_test"), seed)
    from basin_bmp_sim.execution.annual.generation import AnnualPlacementGenerator
    wrong_seed = replace(realization, seed=42)
    with pytest.raises(ValueError, match="ID/seed"):
        AnnualPlacementGenerator(ctx, cfg, replay=wrong_seed).validate_replay(ctx, 1, seed)
    wrong_domain = replace(realization, parcel_ids_digest="deadbeef")
    with pytest.raises(ValueError, match="parcel IDs"):
        AnnualPlacementGenerator(ctx, cfg, replay=wrong_domain).validate_replay(ctx, 1, seed)
    with pytest.raises(ValueError, match="schema version"):
        AnnualReplayRecord.from_dict({**realization.to_dict(), "schema_version": 200})


def test_replay_completion_requires_the_pending_response(tmp_path):
    """A saved response cannot be skipped, replaced or completed with new gains.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    import logging
    from basin_bmp_sim.execution.annual.generation import AnnualPlacementGenerator
    from basin_bmp_sim.science.bmp_response.records import BMPResponseInputs

    saved = AnnualReplayRecord.load(Path(__file__).parent / "golden/coupled_replay_v1.json")
    payload, cfg, seed = _case("mixed_budget", tmp_path)
    inputs = native_inputs(payload)
    ctx = AnnualPlacementContext(cfg, inputs.science, inputs.placement, logging.getLogger("replay_boundary"), seed)
    generator = AnnualPlacementGenerator(ctx, cfg, replay=saved)
    generator.validate_replay(ctx, 1, seed)
    initial_rng = deepcopy(ctx.rng.bit_generator.state)
    request = generator.next_realization(ctx)
    assert isinstance(request, BMPResponseInputs)
    with pytest.raises(RuntimeError, match="Complete the current replay"):
        generator.next_realization(ctx)
    with pytest.raises(ValueError, match="pending placement"):
        generator.complete_scenario(ctx, 1, seed)
    with pytest.raises(ValueError, match="response inputs"):
        generator.complete_placement(ctx, replace(request, failed=not request.failed),
                                     recovery_gains=request.recovery_gains)
    with pytest.raises(ValueError, match="recovery gains"):
        generator.complete_placement(ctx, request,
                                     recovery_gains=request.recovery_gains + (.25,))
    assert generator.total_bmp == 0
    while request is not None:
        generator.complete_placement(ctx, request, recovery_gains=request.recovery_gains)
        request = generator.next_realization(ctx)
    assert generator.complete_scenario(ctx, 1, seed) == saved
    assert ctx.rng.bit_generator.state == initial_rng
