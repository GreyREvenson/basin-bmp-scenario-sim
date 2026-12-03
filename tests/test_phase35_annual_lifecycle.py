"""Shared annual transaction and explicit scientific state regressions."""
from __future__ import annotations

import logging
import numpy as np
import pytest

from basin_bmp_sim.interfaces.bmi import ExternalWatershedModelBmi, WatershedModelBmi
from basin_bmp_sim.interfaces.placement_exchange import placement_arrays
from basin_bmp_sim.implementation.coupled_generator import CoupledImplementationGenerator
from basin_bmp_sim.science.formulations.annual_realization import AnnualModelRealization
from basin_bmp_sim.science.model_context import ScenarioModelContext
from basin_bmp_sim.science.formulations.builder import build_method_plan
from basin_bmp_sim.bmp.response_method_registry import RESPONSE_IMPLEMENTATIONS
from test_phase2_scenario_generation import _case
from test_phase10_model_neutral_exchange import IndependentToyBackend, _domain


@pytest.mark.parametrize('external', [False, True])
def test_shared_numeric_transaction_guards_and_reset(tmp_path, external):
    shared, cfg, seed = _case('mixed_budget', tmp_path)
    ctx = ScenarioModelContext(cfg, shared, logging.getLogger('phase35'), seed)
    if external:
        domain = _domain(ctx)
        model = ExternalWatershedModelBmi(domain, IndependentToyBackend(domain), ctx.rng)
    else:
        model = WatershedModelBmi(ctx, ctx.logger)
    with pytest.raises(RuntimeError, match='initialize'):
        model.set_value('coupling__generator_rng_state_utf8', np.array([], dtype='uint8'))
    model.initialize()
    try:
        with pytest.raises(RuntimeError, match='cost'):
            model.set_value('placement__cost', np.array([0.0]))
        with pytest.raises(RuntimeError, match='incomplete'):
            model.update()
        generator = CoupledImplementationGenerator(ctx, cfg)
        placement = generator.next_realization(ctx)
        for name, values in placement_arrays(placement, ctx).items():
            model.set_value(name, np.asarray(values))
        model.set_value('scenario__identifier', np.array([0], dtype='int64'))
        with pytest.raises(ValueError, match='positive'):
            model.update()
        model.set_value('scenario__identifier', np.array([1], dtype='int64'))
        model.update()
        assert model.get_current_time() == 1.0
        with pytest.raises(RuntimeError, match='pending placement'):
            model.set_value('placement__cps_code', model.get_value_ptr('placement__cps_code').copy())
        with pytest.raises(RuntimeError, match='placement__cost'):
            model.complete_pending()
        with pytest.raises(ValueError, match='nonnegative'):
            model.set_value('placement__cost', np.array([-1.0]))
        model.set_value('placement__cost', np.array([3.0]))
        assert model.complete_pending()['cost_usd'] == 3.0
        assert model.get_value_ptr('placement__recovery_gains').size == 0
        with pytest.raises(RuntimeError, match='No pending'):
            model.complete_pending()
        with pytest.raises(RuntimeError, match='incomplete'):
            model.update()
    finally:
        model.finalize()
    with pytest.raises(RuntimeError, match='initialize'):
        model.update()


def test_external_initial_snapshot_read_once_and_domain_detached(tmp_path, monkeypatch):
    shared, cfg, seed = _case('mixed_budget', tmp_path)
    ctx = ScenarioModelContext(cfg, shared, logging.getLogger('phase35.snapshot'), seed)
    domain = _domain(ctx)
    backend = IndependentToyBackend(domain)
    original = backend.snapshot
    calls = []
    def snapshot():
        calls.append(True)
        return original()
    monkeypatch.setattr(backend, 'snapshot', snapshot)
    model = ExternalWatershedModelBmi(domain, backend, ctx.rng)
    model.initialize()
    try:
        assert len(calls) == 1
        assert not np.shares_memory(model.get_value_ptr('domain__parcel_area_ha'), domain.parcel_area_ha)
    finally:
        model.finalize()


def test_resolved_bmp_methods_stable_for_realization(monkeypatch):
    plan = build_method_plan({}, 'statistical')
    method = plan.bmp_response(340)
    monkeypatch.delitem(RESPONSE_IMPLEMENTATIONS['infield'], method.identifier)
    assert plan.bmp_response(340) is method
    with pytest.raises(ValueError, match='Unregistered BMP response'):
        build_method_plan({}, 'statistical')


def test_plet_state_has_single_pathway_array_and_no_legacy_groundwater(tmp_path):
    shared, cfg, seed = _case('mixed_budget', tmp_path)
    ctx = ScenarioModelContext(cfg, shared, logging.getLogger('phase35.state'), seed)
    realization = AnnualModelRealization.initialize(ctx, ctx.logger)
    state = realization.load_state
    assert ctx.current_pathway_load_rates is state.pathway_load_rates
    assert not np.shares_memory(state.baseline_pathway_load_rates, state.pathway_load_rates)
    assert not hasattr(state, 'untreated_groundwater_load_rates')
    assert not hasattr(ctx, 'current_untreated_groundwater_load_rates')
    np.testing.assert_array_equal(realization.baseline_load_rates, state.pathway_load_rates.sum(axis=2))
