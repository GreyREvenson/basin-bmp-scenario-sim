"""BMI 2.0 facade for an annual PLET/RUSLE or statistical realization.

A prepared, validated ScenarioModelContext is injected because constructing
it requires project-specific geospatial and stochastic inputs. The production
coupler uses numeric BMI inputs; direct Python callers may also queue a native
placement. Both preserve recovery-before-cost ordering.
"""
from __future__ import annotations

from typing import Any

import numpy as np

from basin_bmp_sim.interfaces.bmi.annual_watershed_bmi import AnnualWatershedBmi
from basin_bmp_sim.interfaces.domain_exchange import export_placement_domain
from basin_bmp_sim.interfaces.placement_exchange import PLACEMENT_FIELDS, placement_from_arrays
from basin_bmp_sim.science.assemblies.annual_model_realization import AnnualModelRealization


class WatershedModelBmi(AnnualWatershedBmi):
    """Expose scientific baseline, treated loads, and delivered mass changes."""

    def __init__(self, ctx: Any = None, logger: Any = None):
        super().__init__(name="Basin BMP annual watershed model")
        self._ctx = ctx
        self._logger = logger
        self._owns_context = False
        self._scientific: AnnualModelRealization | None = None
        self._queued = None
        self._scenario_id = 1

    @property
    def native_model(self) -> AnnualModelRealization:
        if self._scientific is None:
            raise RuntimeError("Call initialize() before accessing the watershed model")
        return self._scientific

    def initialize(self, config_file: str = "") -> None:
        if self._initialized:
            raise RuntimeError("BMI watershed model is already initialized")
        if self._ctx is None:
            if not config_file:
                raise ValueError("BMI watershed model requires a startup manifest path")
            from basin_bmp_sim.interfaces.component_bootstrap import ComponentStartup, build_scientific_context
            spec = ComponentStartup.read(config_file)
            self._ctx = build_scientific_context(spec, logger=self._logger)
            self._logger = self._ctx.logger
            self._owns_context = True
        elif config_file:
            raise ValueError("A prepared-context BMI watershed model cannot accept a startup manifest")
        self._scientific = AnnualModelRealization.initialize(self._ctx, self._logger)
        self._publish_model_state()
        self._initialize_exchange(self._ctx, export_placement_domain(self._ctx), self._ctx.rng)

    def _publish_model_state(self) -> None:
        model = self.native_model
        reduced = np.array([
            model.delivered_reductions[pol][oid]
            for pol in self._ctx.pollutants for oid in self._ctx.outlet_oids
        ], dtype=np.float64)
        self._publish({
            "model__parcel_count": len(self._ctx.parcel_ids),
            "model__pollutant_count": len(self._ctx.pollutants),
            "model__outlet_count": len(self._ctx.outlet_oids),
            "model__parcel_baseline_load_rate": model.baseline_load_rates.flatten(order="C"),
            "model__parcel_current_load_rate": model.load_rates.flatten(order="C"),
            "model__outlet_removed_mass": reduced,
        })

    def set_placement(self, placement, scenario_id: int = 1) -> None:
        """Queue one native placement; caller retains ownership of cost RNG."""
        if not self._initialized:
            raise RuntimeError("Call initialize() before queueing a placement")
        if self._queued is not None or self._pending is not None:
            raise RuntimeError("Complete the previous placement before queueing another")
        self._queued = placement
        self._scenario_id = int(scenario_id)
        self._end_time = self._time + 1.0

    def set_value(self, name: str, src: np.ndarray) -> None:
        if self._queued is not None:
            if name in PLACEMENT_FIELDS:
                raise RuntimeError("Cannot overwrite a queued or pending placement")
            if name == "scenario__identifier":
                raise RuntimeError("Cannot change scenario identifier during BMP response")
        super().set_value(name, src)

    def update(self) -> None:
        self._require_update()
        if self._queued is None:
            self._scenario_id = self._placement_scenario_id()
            placement = placement_from_arrays(self._values, self._ctx)
        else:
            placement = self._queued
        self._pending = self.native_model.apply_placement(placement, self._scenario_id)
        self._queued = None
        self._publish_response(self._pending.recovery_gains)

    @property
    def pending_recovery_gains(self) -> tuple[float, ...]:
        if self._pending is None:
            raise RuntimeError("No pending BMP response")
        return self._pending.recovery_gains

    def _complete_response(self, cost_usd: float) -> dict:
        return self.native_model.complete_placement(self._pending, cost_usd)

    def finalize(self) -> None:
        super().finalize()
        self._scientific = None
        self._queued = None
        if self._owns_context:
            self._ctx = None
            self._owns_context = False
