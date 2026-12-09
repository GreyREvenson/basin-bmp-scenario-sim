"""AFO source accounting and conservation checks owned by the scientific model."""
from __future__ import annotations

from basin_bmp_sim.science.annual.state import AnnualResponseState
import numpy as np

def build_operation_budget_rows(ctx, sid: int, manure_df, *, response_state: AnnualResponseState) -> list[dict]:
    """Compute per-operation nutrient allocation budgets and enforce conservation.

    Parameters
    ----------
    ctx : AnnualScientificContext or object
        Annual scientific context providing the full parcel/pollutant order,
        prepared model inputs, named random streams, and scientific
        configuration; realization loads are owned separately by the response
        state.
    sid : int
        One-based realization identifier used in outputs or reproducible random
        streams.
    manure_df : pandas.DataFrame
        Baseline manure-ledger rows with operation IDs and production,
        available, applied, and exported nutrient masses in kg/yr.
    response_state : AnnualResponseState
        Mutable response state for the current realization, including pathway
        loads and AFO accounting.

    Returns
    -------
    list of dict
        One row per operation and realization, with produced, available,
        applied, and exported nitrogen/phosphorus masses in kg/yr, plus final
        values after collection-changing BMPs.

    Raises
    ------
    AssertionError
        If the baseline allocated nitrogen or phosphorus mass does not conserve
        the operation-available mass within numerical tolerance.
    """
    # One row per operation prevents accidentally summing replicated
    # operation-wide excretion figures across multiple receiving fields.
    budget_rows = []
    for op_id, grouped in manure_df.groupby("afo_id", sort=True):
        first = grouped.iloc[0]
        budget = {"scenario": sid, "afo_id": op_id,
                  "receiver_count": len(grouped)}
        for source, target in (
            ("animal_n_produced_kg", "tn_produced_kg"),
            ("animal_p_produced_kg", "tp_produced_kg"),
            ("operation_available_tn_kg", "tn_available_kg"),
            ("operation_available_tp_kg", "tp_available_kg"),
        ):
            budget[target] = float(first[source])
        for key in ("tn_applied_kg", "tp_applied_kg",
                    "tn_exported_kg", "tp_exported_kg"):
            budget[key] = float(grouped[key].sum())
        op_state = response_state.afo.operations.get(op_id)
        if op_state:
            for nutrient in ("tn", "tp"):
                full = op_state["available_full"][nutrient.upper()]
                budget[f"final_{nutrient}_available_kg"] = full * op_state["current_collection"]
                budget[f"final_{nutrient}_applied_kg"] = full * op_state["current_collection"]
                pol_idx = next(i for i, pol in enumerate(ctx.inputs.pollutants)
                               if str(pol).upper() == nutrient.upper())
                budget[f"final_{nutrient}_exported_kg"] = sum(
                    source["current_rate"] * float(ctx.inputs.parcel_area_ha[source["parcel_idx"]])
                    for source in op_state["sources"] if source["pol_idx"] == pol_idx
                )
        for nutrient in ("tn", "tp"):
            if not np.isclose(budget[f"{nutrient}_available_kg"], budget[f"{nutrient}_applied_kg"], rtol=1e-10, atol=1e-8):
                raise AssertionError(f"AFO {op_id}: non-conserved {nutrient} allocation")
        budget_rows.append(budget)
    return budget_rows


def build_load_component_rows(ctx, sid: int, *, response_state: AnnualResponseState) -> list[dict]:
    """Expose initial and final direct-feedlot/manure-field source contributions.

    Parameters
    ----------
    ctx : AnnualScientificContext or object
        Annual scientific context providing the full parcel/pollutant order,
        prepared model inputs, named random streams, and scientific
        configuration; realization loads are owned separately by the response
        state.
    sid : int
        One-based realization identifier used in outputs or reproducible random
        streams.
    response_state : AnnualResponseState
        Mutable response state for the current realization, including pathway
        loads and AFO accounting.

    Returns
    -------
    list of dict
        One row per parcel and pollutant containing initial and final direct-
        feedlot and manure-field mass by pathway, in kg/yr; empty when AFO
        source accounting is inactive.
    """
    if response_state.afo.feedlot_pathway_rates is None:
        return []
    component_rows = []
    for idx, pid in enumerate(ctx.inputs.parcel_ids):
        area_ha = float(ctx.inputs.parcel_area_ha[idx])
        for pol_idx, pollutant in enumerate(ctx.inputs.pollutants):
            row = {"scenario": sid, "pid": str(pid), "pollutant": pollutant}
            for label, initial, final in (
                ("direct_feedlot", response_state.afo.baseline_feedlot_pathway_rates,
                 response_state.afo.feedlot_pathway_rates),
                ("manure_field", response_state.afo.baseline_manure_pathway_rates,
                 response_state.afo.manure_pathway_rates),
            ):
                for path_idx, path in enumerate(ctx.inputs.pathway_names):
                    row[f"baseline_{label}_{path}_kg_yr"] = float(initial[idx, pol_idx, path_idx]) * area_ha
                    row[f"final_{label}_{path}_kg_yr"] = float(final[idx, pol_idx, path_idx]) * area_ha
            component_rows.append(row)
    return component_rows
