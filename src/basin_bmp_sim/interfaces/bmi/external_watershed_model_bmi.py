"""BMI adapter for an independently implemented *annual* watershed backend.

Only the explicit annual-model contract and the published BMI variable catalog
are required; no PLET, RUSLE, AFO, native Model, or context classes are imported.
The backend is responsible for scientific validity and its own mass balance.
"""
from __future__ import annotations

import numpy as np

from basin_bmp_sim.interfaces.annual_model_contract import (
    AnnualBMPPlacement, AnnualLoadSnapshot, AnnualModelDomain, AnnualWatershedBackend,
)
from basin_bmp_sim.interfaces.bmi.annual_watershed_bmi import AnnualWatershedBmi


class ExternalWatershedModelBmi(AnnualWatershedBmi):
    """Exchange-model facade implementing the same BMI model variables.

    Construct with an explicit domain, backend and *scenario worker RNG*.
    No source YAML, prepared driver payload or project-internal scientific
    context is required. The live generator must publish the *same* ordered
    index manifest, and the coupler must preserve RNG exchange boundaries.
    """

    def __init__(self, domain: AnnualModelDomain, backend: AnnualWatershedBackend,
                 rng: np.random.Generator):
        super().__init__(name="External annual watershed model")
        self.domain = domain
        self.backend = backend
        self.rng = rng

    def _publish_model_state(self) -> None:
        snapshot = self.backend.snapshot()
        if not isinstance(snapshot, AnnualLoadSnapshot):
            raise ValueError("Annual watershed backend snapshot must be AnnualLoadSnapshot")
        state = snapshot.validated(self.domain)
        self._publish({
            "model__parcel_count": len(self.domain.parcel_ids),
            "model__pollutant_count": len(self.domain.pollutants),
            "model__outlet_count": len(self.domain.outlet_oids),
            "model__parcel_baseline_load_rate": state.baseline_rates.ravel(order="C").copy(),
            "model__parcel_current_load_rate": state.current_rates.ravel(order="C").copy(),
            "model__outlet_removed_mass": state.outlet_removed_kg.ravel(order="C").copy(),
        })

    def initialize(self, config_file: str = "") -> None:
        if self._initialized:
            raise RuntimeError("External BMI watershed model is already initialized")
        if config_file:
            raise ValueError("External backend is configured at construction, not through a project YAML")
        self.backend.initialize(self.rng)
        # Read and validate the initial snapshot once before exposing the interface.
        self._publish_model_state()
        domain_values = {k: v.copy() for k, v in self.domain.domain_values().items()}
        self._initialize_exchange(self.domain, domain_values, self.rng)

    def update(self) -> None:
        self._require_update()
        sid = self._placement_scenario_id()
        placement = AnnualBMPPlacement.from_bmi(self._values, self.domain)
        gains = np.asarray(self.backend.apply_bmp(placement, sid, self.rng), dtype=np.float64)
        if (gains.ndim != 1 or not np.isfinite(gains).all() or
                (gains < 0).any() or (gains > 1).any()):
            raise ValueError("Annual watershed backend recovery gains must lie in [0, 1]")
        self._pending = True
        self._publish_response(gains)

    def _complete_response(self, cost_usd: float) -> dict:
        return dict(self.backend.complete_bmp(cost_usd))

    def finalize(self) -> None:
        if self._initialized:
            self.backend.finalize()
        super().finalize()
