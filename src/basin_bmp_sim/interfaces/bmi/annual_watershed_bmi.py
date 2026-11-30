"""Shared numeric placement transaction, independent of scientific backend."""
from __future__ import annotations
import numpy as np
from basin_bmp_sim.interfaces.bmi.array_component import BmiArrayComponent
from basin_bmp_sim.interfaces.coupling_lifecycle import LIFECYCLE_SCHEMA_VERSION
from basin_bmp_sim.interfaces.exchange_variables import MODEL_VARIABLES
from basin_bmp_sim.interfaces.domain_index_contract import index_contract_values
from basin_bmp_sim.interfaces.rng_exchange import encode_rng_state, decode_rng_state
from basin_bmp_sim.interfaces.annual_model_contract import PLACEMENT_FIELDS
from basin_bmp_sim.interfaces.bmi.record_exchange import encode_bmp_record


class AnnualWatershedBmi(BmiArrayComponent):
    """Own the placement, RNG, cost and completion exchange lifecycle only."""

    def __init__(self, *, name: str):
        super().__init__(MODEL_VARIABLES, name=name)
        self._received: set[str] = set()
        # Native adapters hold the response object; external adapters hold a marker.
        self._pending = None
        self._cost_received = False
        self._exchange_rng = None

    def _initialize_exchange(self, domain, domain_values, rng: np.random.Generator) -> None:
        self._time = self._end_time = 0.0
        self._received.clear()
        self._pending = None
        self._cost_received = False
        self._exchange_rng = rng
        self._publish({
            **index_contract_values(domain),
            "coupling__lifecycle_schema_version": LIFECYCLE_SCHEMA_VERSION,
            **domain_values,
            "coupling__model_rng_state_utf8": encode_rng_state(rng),
            "coupling__generator_rng_state_utf8": [],
            **{name: ([] if meta.rank else 0) for name, meta in self._metadata.items()
               if meta.intent == "input"},
            "scenario__identifier": 1,
            "placement__recovery_effect_scale": 1.0,
            "placement__cost": 0.0,
            "placement__recovery_gains": [],
            "model__last_bmp_record_utf8": [],
        })
        self._initialized = True

    def set_value(self, name: str, src: np.ndarray) -> None:
        if not self._initialized:
            raise RuntimeError("Call initialize() before setting BMI variables")
        if name in PLACEMENT_FIELDS and self._pending is not None:
            raise RuntimeError("Cannot overwrite a pending placement")
        if name == "scenario__identifier" and self._pending is not None:
            raise RuntimeError("Cannot change scenario identifier during BMP response")
        if name == "placement__cost":
            if self._pending is None:
                raise RuntimeError("BMP cost must be supplied after scientific model update")
            cost = self._source(src, "float64")
            if cost.size != 1 or cost[0] < 0:
                raise ValueError("Annual BMI BMP cost must be finite and nonnegative")
        if name == "coupling__generator_rng_state_utf8":
            # Validate before mutating either BMI buffers or the RNG.
            state = decode_rng_state(src, self._exchange_rng)
        super().set_value(name, src)
        if name in PLACEMENT_FIELDS:
            self._received.add(name)
            if len(self._received) == len(PLACEMENT_FIELDS):
                self._end_time = self._time + 1.0
        elif name == "coupling__generator_rng_state_utf8":
            self._exchange_rng.bit_generator.state = state
        elif name == "placement__cost":
            self._cost_received = True

    def _require_update(self) -> None:
        if not self._initialized:
            raise RuntimeError("Call initialize() before update()")
        if self._pending is not None:
            raise RuntimeError("Complete the current BMP response before update()")

    def _placement_scenario_id(self) -> int:
        missing = set(PLACEMENT_FIELDS) - self._received
        if missing:
            raise RuntimeError(f"Queue a placement: BMI inputs are incomplete: {sorted(missing)}")
        sid = int(self._read("scenario__identifier")[0])
        if sid < 1:
            raise ValueError("BMI scenario identifier must be positive")
        return sid

    def _publish_response(self, gains) -> None:
        self._cost_received = False
        self._received.clear()
        self._time += 1.0
        self._publish_model_state()
        self._publish({
            "placement__recovery_gains": gains,
            "coupling__model_rng_state_utf8": encode_rng_state(self._exchange_rng),
        })

    def complete_pending(self, cost_usd: float | None = None) -> dict:
        if self._pending is None:
            raise RuntimeError("No pending annual BMI scientific response")
        if cost_usd is None:
            if not self._cost_received:
                raise RuntimeError("Transfer placement__cost before completing the model response")
            cost_usd = float(self._read("placement__cost")[0])
        if not np.isfinite(cost_usd) or cost_usd < 0:
            raise ValueError("Annual BMI BMP cost must be finite and nonnegative")
        record = self._complete_response(float(cost_usd))
        # Once science has completed, never repeat it on a publication error.
        self._pending = None
        self._cost_received = False
        encoded = encode_bmp_record(record)
        self._publish_model_state()
        self._publish({
            "placement__recovery_gains": [],
            "model__last_bmp_record_utf8": encoded,
            "coupling__model_rng_state_utf8": encode_rng_state(self._exchange_rng),
        })
        return record

    def finalize(self) -> None:
        super().finalize()
        self._received.clear()
        self._pending = None
        self._cost_received = False
        self._exchange_rng = None
