"""Host and practice selection inputs for a native annual placement run."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import logging
from types import SimpleNamespace
from typing import Any, Mapping

import pandas as pd

from basin_bmp_sim.bmp_generation.selection import _get_bmp_selection_probs
from basin_bmp_sim.common.columns import COL_CPS, COL_PID, COL_PROBABILITY
from basin_bmp_sim.domain.annual_input_keys import (
    DATA_AVG_AREA_HA,
    DATA_AVG_PERIM_M,
    DATA_BMP_COST,
    DATA_CPS,
    DATA_PARCEL_P,
)


def feedlot_cost_inputs_from_loaded(afo: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """Retain the ordered host footprints and optional per-practice cost dimensions.

    Parameters
    ----------
    afo : Mapping[str, Any] | None
        Prepared animal-feeding-operation inputs, including operation, animal,
        and receiving-field data when configured.

    Returns
    -------
    dict or None
        Independent operation footprints and optional per-practice costing
        dimensions, excluding scientific animal/manure inputs; ``None`` when no
        AFO data are supplied.
    """
    if not afo:
        return None
    fields = ("afo_id", "pid", "feedlot_area_ha")
    return {
        "operations": tuple(
            {key: operation[key] for key in fields if key in operation}
            for operation in afo.get("operations", ())
        ),
        "feedlot_cost_dimensions": deepcopy(afo.get("feedlot_cost_dimensions", {})),
    }


@dataclass(frozen=True)
class PreparedPlacementInputs:
    """Ordered placement choices and cost assumptions shared across realizations."""

    parcel_selection_ids: tuple[str, ...]
    parcel_selection_probs: tuple[float, ...]
    selection_source_idxs: tuple[int, ...]
    bmp_cps: tuple[int, ...]
    bmp_selection_probs: tuple[float, ...]
    bmp_cost: pd.DataFrame | None = None
    avg_area_ha: float | None = None
    avg_perim_m: float | None = None
    afo_cost_inputs: dict[str, Any] | None = None

    @classmethod
    def from_loaded(
        cls, cfg: Mapping[str, Any], data: Mapping[str, Any],
        pid_to_index: Mapping[str, int], logger: logging.Logger,
    ) -> PreparedPlacementInputs:
        """Resolve validated row order and full-domain indices before any draws.

        Parameters
        ----------
        cfg : mapping
            Physical generation configuration supplying deterministic/stochastic
            selection options and any cost-based practice weighting.
        data : Mapping[str, Any]
            Validated annual input bundle returned by the input loader.
        pid_to_index : Mapping[str, int]
            Map from canonical parcel ID to its position in the full hydrologic
            domain.
        logger : logging.Logger
            Logger receiving validation, preparation, or realization diagnostics;
            framework loggers also support the verbose level.

        Returns
        -------
        PreparedPlacementInputs
            Placement snapshot containing ordered parcel/practice choices,
            normalized selection probabilities, full-domain indices, and copies of
            cost inputs.
        """
        selection = data[DATA_PARCEL_P]
        if selection is None:
            parcel_ids = ()
            parcel_weights = ()
            bmp_cps = tuple(sorted(int(cps) for cps in data[DATA_CPS]))
            bmp_weights = ()
        else:
            parcel_ids = tuple(selection[COL_PID].astype(str))
            parcel_weights = tuple(selection[COL_PROBABILITY].astype(float))
            # The cost/selection helpers read configuration and loaded tables
            # during preparation only. Neither these inputs nor the logger are
            # retained by the prepared record.
            lookup = SimpleNamespace(cfg=cfg, data=data, logger=logger)
            probabilities = _get_bmp_selection_probs(lookup)
            bmp_cps = tuple(probabilities[COL_CPS].astype(int))
            bmp_weights = tuple(probabilities[COL_PROBABILITY].astype(float))
        cost = data.get(DATA_BMP_COST)
        return cls(
            parcel_selection_ids=parcel_ids,
            parcel_selection_probs=parcel_weights,
            selection_source_idxs=tuple(pid_to_index[pid] for pid in parcel_ids),
            bmp_cps=bmp_cps,
            bmp_selection_probs=bmp_weights,
            bmp_cost=None if cost is None else cost.copy(deep=True),
            avg_area_ha=data.get(DATA_AVG_AREA_HA),
            avg_perim_m=data.get(DATA_AVG_PERIM_M),
            afo_cost_inputs=feedlot_cost_inputs_from_loaded(data.get("afo_inputs")),
        )
