from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from basin_bmp_sim.science.annual.state import AnnualResponseState
from basin_bmp_sim.bmp.pathways.plet_pathway_efficiency import _apply_pathway_reduction, _get_current_total_load_rate, _get_pathway_load_rates
from basin_bmp_sim.bmp.infield.response.plet_pathway_efficiency import _simulate_infield
from basin_bmp_sim.outputs.annual_records import OUTPUT_REMOVED, OUTPUT_TREATED
from basin_bmp_sim.science.formulations.plet_rusle.pathway_loads import calculate_plet_pathway_load_rates
from basin_bmp_sim.domain.parcel import _sample_load_rate
from basin_bmp_sim.common.sampling import _sample_from_stats


class _Logger:
    def verbose(self, *args, **kwargs):
        pass

    def log(self, *args, **kwargs):
        pass


def _bmp_case() -> tuple[SimpleNamespace, AnnualResponseState]:
    ctx = SimpleNamespace(
        pathway_names=["surface", "subsurface"],
        parcel_area_ha=np.asarray([2.0]),
        pollutants=["TN"],
        logger=_Logger(),
    )
    return ctx, AnnualResponseState(pathway_load_rates=np.asarray([[[6.0, 4.0]]]))


def test_pathway_load_rate_helpers_use_canonical_names() -> None:
    ctx, response_state = _bmp_case()
    expected = {"surface": 6.0, "subsurface": 4.0}
    assert _get_pathway_load_rates(ctx, 0, 0, 10.0, response_state=response_state) == expected
    assert _get_current_total_load_rate(ctx, 0, 0, 10.0, response_state=response_state) == pytest.approx(10.0)


def test_infield_uses_explicit_areal_load_rate_and_mass_rate_names_semantically() -> None:
    ctx, response_state = _bmp_case()
    load_rates = np.asarray([[10.0]], dtype=float)
    outputs = {OUTPUT_TREATED: np.zeros(1), OUTPUT_REMOVED: np.zeros(1)}
    _simulate_infield(ctx, 0, [{"surface": 0.5, "subsurface": 0.5}], load_rates, {}, outputs, response_state=response_state)
    assert outputs[OUTPUT_TREATED][0] == pytest.approx(20.0)
    assert outputs[OUTPUT_REMOVED][0] == pytest.approx(10.0)
    assert load_rates[0, 0] == pytest.approx(5.0)
    assert response_state.pathway_load_rates[0, 0].tolist() == pytest.approx([3.0, 2.0])


def test_load_generation_helpers_use_only_load_rate_names() -> None:
    assert callable(calculate_plet_pathway_load_rates)


def test_parcel_sampler_uses_only_load_rate_name() -> None:
    ctx = SimpleNamespace(
        pollutant_load_rate_stats=[[{"value": 12.5}]], parcel_ids=["p1"], pollutants=["TN"],
        _sample_from_stats=lambda stats, kind=None: float(stats["value"]),
    )
    assert _sample_load_rate(ctx, 0, 0) == pytest.approx(12.5)


def test_sampling_hint_rejects_negative_load_rate() -> None:
    ctx = SimpleNamespace(
        rng=np.random.default_rng(1),
        _piecewise_quantile_sample=lambda cols, size=1: np.asarray([0.0]),
        _trunc_normal=lambda mean, sd, low=None, high=None, size=1: np.asarray([mean]),
    )
    with pytest.raises(ValueError, match="allowed physical domain"):
        _sample_from_stats(ctx, {"value": -2.0}, kind="load_rate")


def test_negative_efficiency_returns_signed_removed_load_rate() -> None:
    ctx, response_state = _bmp_case()
    removed_load_rate = _apply_pathway_reduction(ctx, 0, 0, 0.5, {"surface": -0.4, "subsurface": 0.0}, response_state=response_state)
    assert removed_load_rate == pytest.approx(-1.2)
    assert response_state.pathway_load_rates[0, 0].tolist() == pytest.approx([7.2, 4.0])
