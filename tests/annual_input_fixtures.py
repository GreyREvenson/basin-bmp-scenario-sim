"""Adapt the hand-built prepared values used by the historical annual golden cases."""
from dataclasses import fields

from basin_bmp_sim.bmp_generation.annual_inputs import PreparedPlacementInputs, feedlot_cost_inputs_from_loaded
from basin_bmp_sim.execution.annual.runner import NativeAnnualInputs
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs


def science_inputs(payload):
    """Adapt the fixture payload into prepared annual scientific inputs.

    Parameters
    ----------
    payload : object
        Synthetic serialized or scientific payload used by the test.

    Returns
    -------
    PreparedAnnualInputs
        Result of the fixture call to ``PreparedAnnualInputs``.
    """
    values = {field.name: payload[field.name] for field in fields(PreparedAnnualInputs)
              if field.name in payload}
    for name in ("parcel_ids", "pollutants", "parcel_area_ha", "parcel_perim_m", "outlet_oids",
                 "bmp_cps", "pathway_names"):
        if name in values:
            values[name] = tuple(values[name])
    for name in ("parcel_out_oids", "parcel_up_idxs"):
        values[name] = tuple(tuple(row) for row in values[name])
    if "feedlot_bmp_cps" in values:
        values["feedlot_bmp_cps"] = frozenset(values["feedlot_bmp_cps"])
    if values.get("afo_inputs") is not None:
        values["afo_inputs"] = {key: value for key, value in values["afo_inputs"].items()
                                if key != "feedlot_cost_dimensions"}
    return PreparedAnnualInputs(**values)


def native_inputs(payload):
    """Combine the fixture science and placement inputs for native execution.

    Parameters
    ----------
    payload : object
        Synthetic serialized or scientific payload used by the test.

    Returns
    -------
    NativeAnnualInputs
        Result of the fixture call to ``NativeAnnualInputs``.
    """
    data = payload["data"]
    placement = PreparedPlacementInputs(
        parcel_selection_ids=tuple(payload["parcel_selection_ids"]),
        parcel_selection_probs=tuple(payload["parcel_selection_probs"]),
        selection_source_idxs=tuple(payload["selection_source_idxs"]),
        bmp_cps=tuple(payload["bmp_cps"]),
        bmp_selection_probs=tuple(payload["bmp_selection_probs"]),
        bmp_cost=data.get("bmp_cost"),
        avg_area_ha=data.get("avg_area_ha"),
        avg_perim_m=data.get("avg_perim_m"),
        afo_cost_inputs=feedlot_cost_inputs_from_loaded(payload.get("afo_inputs")),
    )
    return NativeAnnualInputs(science_inputs(payload), placement)
