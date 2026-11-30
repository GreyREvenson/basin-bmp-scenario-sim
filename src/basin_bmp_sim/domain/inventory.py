"""Physical BMP inventory contract, shared by generation and evaluation."""
from __future__ import annotations

import json
import math

from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text

INVENTORY_SCHEMA_VERSION = 1


def validate_inventory(inventory: dict) -> None:
    """Validate the physical inventory v1 exchange (not scientific suitability).

    Metadata is descriptive; treatment fractions are authoritative. No geometry,
    parcel-domain completeness, or model-specific physical constraints are inferred.
    """
    fields(inventory, {"schema_version", "kind", "realization_id", "seed", "stop_reason",
                       "bmp_count", "total_cost_usd", "placements"}, set(), "inventory")
    if integer(inventory["schema_version"], "inventory schema") != INVENTORY_SCHEMA_VERSION or inventory["kind"] != "bmp_inventory":
        raise ValueError("Expected physical BMP inventory schema v1")
    integer(inventory["realization_id"], "realization_id", 1)
    integer(inventory["seed"], "inventory seed", high=2**64-1)
    if inventory["stop_reason"] not in ("placement_limit", "eligibility_exhausted", "budget_limit"):
        raise ValueError("Unknown inventory stop_reason")
    placements = list_value(inventory["placements"], "placements")
    if integer(inventory["bmp_count"], "bmp_count") != len(placements):
        raise ValueError("bmp_count does not match placements")
    pairs, costs = set(), []
    for index, placement in enumerate(placements, 1):
        fields(placement, {"placement_id", "pid", "cps", "cost_usd", "design"}, set(), "placement")
        if integer(placement["placement_id"], "placement_id", 1) != index:
            raise ValueError("placement_id must follow inventory order")
        pair = (text(placement["pid"], "pid"), integer(placement["cps"], "cps", 1))
        if pair in pairs:
            raise ValueError("Duplicate parcel/CPS placement")
        pairs.add(pair)
        cost = placement["cost_usd"]
        costs.append(None if cost is None else finite(cost, "cost_usd", nonnegative=True))
        design = fields(placement["design"], {"family", "metadata", "cost_quantity_ha", "treated"}, set(), "design")
        text(design["family"], "design family")
        if not isinstance(design["metadata"], dict):
            raise ValueError("design metadata must be a mapping")
        finite(design["cost_quantity_ha"], "cost_quantity_ha", nonnegative=True)
        seen = set()
        for treatment in list_value(design["treated"], "treated"):
            fields(treatment, {"pid", "fraction"}, set(), "treatment")
            pid = text(treatment["pid"], "treated pid")
            fraction = finite(treatment["fraction"], "treated fraction", nonnegative=True)
            if pid in seen or fraction > 1:
                raise ValueError("Duplicate treated parcel or fraction outside [0, 1]")
            seen.add(pid)
    total = inventory["total_cost_usd"]
    if any(cost is None for cost in costs):
        if total is not None:
            raise ValueError("Inventory with unknown placement costs must have unknown total cost")
    elif total is None or not math.isclose(finite(total, "total_cost_usd", nonnegative=True),
                                          sum(costs), rel_tol=1e-12, abs_tol=1e-9):
        raise ValueError("Inventory total cost does not match placements")
    # Reject non-JSON metadata and nonfinite quantities before invoking a model.
    try:
        json.dumps(inventory, allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Inventory must contain finite JSON data") from exc
