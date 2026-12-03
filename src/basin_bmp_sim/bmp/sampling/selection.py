"""BMP selection and load-reduction helpers.

This module contains the logic used to choose best management practices
(BMPs), sample their effectiveness, and apply their impacts to parcel-level
pollutant loads. The functions are implemented as model helpers and operate
on shared model state such as parcel geometry, pollutant load_rates, and
simulation outputs.
"""

from __future__ import annotations

from basin_bmp_sim.implementation.costs import _estimate_costs_for_probabilities

import pandas as pd
import numpy as np
from typing import Any, Union


from basin_bmp_sim.domain.constants import BMP_CPS_NAME_MAP, COL_CPS, COL_PROBABILITY, DATA_BMP_COST, DATA_CPS, CFG_BMP_SEL




def _select_bmp_type(self: Any) -> int:
    """Randomly choose the next BMP CPS code.

    The selection is made from the probability table produced by
    :func:`_get_bmp_selection_probs` and stored on the model as
    ``self.bmp_selection_probs``.

    Returns
    -------
    int
        Selected BMP CPS code.
    """
    idx = self.rng.choice(len(self.bmp_cps), p=self.bmp_selection_probs)
    cps = int(self.bmp_cps[idx])
    self.logger.verbose(f"selected bmp {cps} ({_get_bmp_name(self, cps)})")
    return cps


def _get_bmp_name(self: Any, cps: Union[int, str]) -> str:
    """Return a human-readable BMP name for a CPS code.

    Parameters
    ----------
    self : Model
        Active simulation model instance.
    cps : int or str
        BMP CPS identifier.

    Returns
    -------
    str
        Known BMP name when available, otherwise ``"CPS {code}"``.
    """
    key = int(cps)
    return BMP_CPS_NAME_MAP[key] if key in BMP_CPS_NAME_MAP else f"CPS {key}"


def _get_bmp_selection_probs(self: Any) -> pd.DataFrame:
    """Use validated explicit weights, deterministic cost estimates, or equal weights.

    Explicit CSVs are read by configuration loading, never by this sampler.
    Preserve the supplied row order because it defines the RNG choice index.
    """
    explicit = self.data.get("bmp_selection_table")
    if explicit is not None:
        return explicit
    if self.cfg.get(CFG_BMP_SEL):
        raise ValueError("Configured bmp_sel requires a validated bmp_selection_table in prepared inputs")
    if self.cfg["bmp_sel_prob_via_costs"] and self.data[DATA_BMP_COST] is not None:
        self.logger.info("estimating BMP selection probabilities via cost heuristics")
        return _estimate_costs_for_probabilities(self)[[COL_CPS, COL_PROBABILITY]]
    cps = self.data[DATA_CPS]
    return pd.DataFrame({COL_CPS: cps, COL_PROBABILITY: np.full(len(cps), 1.0 / len(cps))})
