"""Statistical formulation: annual baseline loads by parcel and pathway."""
from __future__ import annotations
from typing import Any, Dict, Tuple
import numpy as np
from basin_bmp_sim.science.annual.state import AnnualResponseState
from basin_bmp_sim.science.afo.mass_balance import initialize_mass_balance
from basin_bmp_sim.common.distributions import sample_group_key
from basin_bmp_sim.science.random_streams import scientific_stream


def initialize_statistical_baseline(ctx, n_pol, logger, *, response_state: AnnualResponseState):
    """Sample baseline parcel and pathway pollutant loads."""
    load_state = None
    afo_assignments = []
    manure_mass_ledger = []
    baseline_load_rates = np.zeros((len(ctx.parcel_ids), n_pol), dtype=float)
    pathway_load_rates = np.zeros(
        (len(ctx.parcel_ids), n_pol, len(ctx.pathway_names)), dtype=float
    )
    load_rate_cache: Dict[Tuple[str, str], float] = {}

    def sample_load(row: Dict[str, Any], pid: str, pollutant: str, pathway: str) -> float:
        key = sample_group_key(
            row, pid=pid, variable=f"load_rate:{pollutant}:{pathway}"
        )
        if key not in load_rate_cache:
            with scientific_stream(ctx, "pollutant_generation", *key):
                load_rate_cache[key] = float(ctx._sample_from_stats(row, kind="load_rate"))
        return load_rate_cache[key]

    for i, _pid in enumerate(ctx.parcel_ids):
        for pol_idx in range(n_pol):
            entry = ctx.pollutant_load_rate_stats[i][pol_idx]
            if ctx.pollutant_load_rate_is_aggregate:
                aggregate_load_rate = sample_load(entry, str(_pid), ctx.pollutants[pol_idx], "aggregate")
                for path_idx, path in enumerate(ctx.pathway_names):
                    pathway_load_rates[i, pol_idx, path_idx] = (
                        aggregate_load_rate * float(ctx.pollutant_load_rate_pathway_fractions[path])
                    )
            else:
                for path_idx, path in enumerate(ctx.pathway_names):
                    pathway_load_rates[i, pol_idx, path_idx] = sample_load(
                        entry[path], str(_pid), ctx.pollutants[pol_idx], path
                    )
            baseline_load_rates[i, pol_idx] = float(np.sum(pathway_load_rates[i, pol_idx, :]))
    response_state.pathway_load_rates = pathway_load_rates
    if (ctx.afo_inputs or {}).get("method") == "mass_based":
        afo_assignments, manure_mass_ledger = initialize_mass_balance(ctx, response_state=response_state)
        baseline_load_rates[:, :] = pathway_load_rates.sum(axis=2)
    logger.info(
        "Generated statistical baseline_load_rates parcel load_rates across pathways: "
        + ", ".join(ctx.pathway_names)
    )

    return baseline_load_rates, load_state, afo_assignments, manure_mass_ledger
