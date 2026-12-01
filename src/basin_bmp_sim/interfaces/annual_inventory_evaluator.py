"""Optional annual water-quality evaluation of a fixed physical BMP inventory.

The core framework does not import this adapter unless selected by a user.
Only response draws are made here: no placement, design or economic sampling.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import logging
import math
from pathlib import Path

from basin_bmp_sim.bmp.practice_registry import design_family
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.validation import fields, finite, integer, list_value
from basin_bmp_sim.config.loading import load_and_validate_all
from basin_bmp_sim.config.settings import normalize_config, resolve_config_paths
from basin_bmp_sim.config.validation.configuration import validate_config
from basin_bmp_sim.domain.constants import (
    OUTPUT_BUFFER_AREA, OUTPUT_CATCHMENT_RATIO, OUTPUT_IMPACTED_PIDS,
    OUTPUT_LINEAR_LENGTH, OUTPUT_PORTION_TREATED, OUTPUT_WETLAND_AREA,
)
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.domain.parcel_graph import iter_full_upstream_by_distance
from basin_bmp_sim.execution.input_provenance import scientific_input_references
from basin_bmp_sim.scenarios.bmp_designs import BMPDesign
from basin_bmp_sim.scenarios.generator import RealizedBMPPlacement, sample_bmp_response
from basin_bmp_sim.scenarios.placement_selection import PlacementChoice
from basin_bmp_sim.science.assemblies.annual_model_realization import AnnualModelRealization
from basin_bmp_sim.science.model_context import ScenarioModelContext
from basin_bmp_sim.science.prepared_inputs import PreparedModelInputs
from basin_bmp_sim.science.routing.outlet_delivery import _accumulate_delivered_bmp_reductions


def _validate_feedlot_practices(configured, declared, afo_inputs):
    """Require explicit agreement on source targeting for fixed inventories."""
    codes = [integer(c, 'feedlot_practice_codes entry', low=1)
             for c in list_value(declared, 'feedlot_practice_codes')]
    if len(set(codes)) != len(codes) or set(codes) != set(configured):
        raise ValueError('feedlot_practice_codes must exactly match configured feedlot_bmp_cps')
    if codes and not afo_inputs:
        raise ValueError('Feedlot inventory evaluation requires configured AFO inputs')
    if any(design_family(c) != 'infield' for c in codes):
        raise ValueError('Feedlot inventory evaluation requires full-host infield design')


def _physical_placement(ctx, record, afo_hosts):
    """Translate IDs without resampling; enforce native treatment semantics."""
    pid, cps = record['pid'], record['cps']
    if cps not in ctx.bmp_cps:
        raise ValueError(f'Inventory CPS {cps} is not configured in the annual model')
    if cps in ctx.feedlot_bmp_cps and pid not in afo_hosts:
        raise ValueError(f'Feedlot inventory placement requires an AFO host parcel: {pid}')
    d = record['design']
    family = design_family(cps)
    if d['family'] != family:
        raise ValueError(f'Inventory design family does not match native CPS {cps}')
    try:
        idx = ctx.pid_to_index[pid]
        treated = tuple((ctx.pid_to_index[t['pid']], float(t['fraction'])) for t in d['treated'])
    except KeyError as exc:
        raise ValueError(f'Inventory parcel ID is absent from the annual model: {exc.args[0]}') from exc
    if not treated or treated[0][0] != idx or treated[0][1] <= 0:
        raise ValueError('Inventory design must treat its host first with positive fraction')
    meta = d['metadata']
    quantity = float(d['cost_quantity_ha'])
    area = float(ctx.parcel_area_ha[idx])

    def agrees(a, b):
        return math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-9)

    if family == 'infield':
        fields(meta, set(), set(), 'infield metadata')
        if treated != ((idx, 1.0),) or not agrees(quantity, area):
            raise ValueError('Infield inventory must treat the entire native host area')
    elif family == 'grassed':
        fields(meta, {OUTPUT_LINEAR_LENGTH, OUTPUT_BUFFER_AREA, OUTPUT_PORTION_TREATED}, set(), 'grassed metadata')
        length = finite(meta[OUTPUT_LINEAR_LENGTH], 'buffer length', nonnegative=True)
        buffer_area = finite(meta[OUTPUT_BUFFER_AREA], 'buffer area', nonnegative=True)
        portion = finite(meta[OUTPUT_PORTION_TREATED], 'portion treated', nonnegative=True)
        if (len(treated) != 1 or not agrees(portion, treated[0][1]) or not agrees(quantity, buffer_area)
                or length > float(ctx.parcel_perim_m[idx]) + 1e-9):
            raise ValueError('Grassed inventory geometry or treatment fraction is inconsistent')
    elif family == 'wetland':
        fields(meta, {OUTPUT_WETLAND_AREA, OUTPUT_CATCHMENT_RATIO, OUTPUT_IMPACTED_PIDS}, set(), 'wetland metadata')
        wet_area = finite(meta[OUTPUT_WETLAND_AREA], 'wetland area', nonnegative=True)
        ratio = finite(meta[OUTPUT_CATCHMENT_RATIO], 'catchment ratio', nonnegative=True)
        ids = [str(ctx.parcel_ids[i]) for i, _ in treated]
        impacted = ','.join(ids) if len(ids) > 1 else ''
        # The native accounting record uses comma-delimited IDs.
        if any(',' in p or p.strip() != p for p in ids):
            raise ValueError('Wetland parcel IDs cannot contain commas or surrounding whitespace')
        upstream = set(iter_full_upstream_by_distance(idx, ctx.parcel_up_idxs, ctx.parcel_ids))
        total_area = sum(float(ctx.parcel_area_ha[i]) * f for i, f in treated)
        if (wet_area <= 0 or wet_area > area + 1e-9 or not agrees(wet_area, quantity)
                or not agrees(total_area, wet_area * (1 + ratio))
                or meta[OUTPUT_IMPACTED_PIDS] != impacted
                or any(i not in upstream for i, _ in treated[1:])):
            raise ValueError('Wetland inventory geometry or upstream treatment is inconsistent with the annual model')
    else:
        raise ValueError(f'Unsupported native design family {family!r}')
    return PlacementChoice(idx, pid, cps), BMPDesign(family, tuple(meta.items()), treated, quantity)


def _outlet_loads(ctx, rates):
    """Compute modeled delivered annual mass (kg/yr), not observed outlet means."""
    delivered = defaultdict(lambda: defaultdict(float))
    _accumulate_delivered_bmp_reductions(ctx, [
        (i, rates[i] * float(ctx.parcel_area_ha[i])) for i in range(len(ctx.parcel_ids))
    ], delivered)
    return delivered


def evaluate_annual_inventory(cfg, shared, inventory, rng, logger, *, feedlot_practice_codes=None):
    """Evaluate one fixed inventory with a newly initialized scientific context."""
    validate_inventory(inventory)
    # Prepared data are read-only; mutable realization arrays belong to ctx.
    ctx = ScenarioModelContext(deepcopy(cfg), shared, logger, seed=0)
    ctx.rng = rng
    _validate_feedlot_practices(ctx.feedlot_bmp_cps,
                                [] if feedlot_practice_codes is None else feedlot_practice_codes,
                                ctx.afo_inputs)
    afo_hosts = {str(op['pid']) for op in (ctx.afo_inputs or {}).get('operations', [])}
    plans = [_physical_placement(ctx, record, afo_hosts) for record in inventory['placements']]
    model = AnnualModelRealization.initialize(ctx, logger)
    baseline = _outlet_loads(ctx, model.baseline_load_rates)
    for choice, design in plans:
        efficiencies, failed, scale = sample_bmp_response(ctx, choice.cps)
        placement = RealizedBMPPlacement(choice, design, efficiencies, failed, scale)
        pending = model.apply_placement(placement, inventory['realization_id'])
        # No economic sampling: complete the scientific accounting transaction.
        # Its internal cost record is discarded, not exposed as an inventory cost.
        model.complete_placement(pending, 0.0)
    scenario = _outlet_loads(ctx, model.load_rates)
    return {f'{pol}_export': {str(oid): {'baseline': baseline[pol][oid],
                                         'scenario': scenario[pol][oid]}
                              for oid in ctx.outlet_oids} for pol in ctx.pollutants}


def create_evaluator(parameters, input_files):
    """Prepare the optional native model using declared assets only.

    ``input_files.model_config`` is the scientific YAML. Every file/directory
    referenced by it must be declared as an evaluation asset so the core runner
    can fingerprint it and protect it against output-path collisions.
    """
    fields(parameters, set(), {'bmp_fail_rate', 'bmp_fail_reduction', 'feedlot_practice_codes'}, 'annual evaluator parameters')
    if 'model_config' not in input_files:
        raise ValueError('Annual evaluator requires input_files.model_config')
    source = Path(input_files['model_config']).resolve(strict=True)
    cfg = read_config(source)
    assets = [Path(p).resolve(strict=True) for p in input_files.values()]
    for label, path in scientific_input_references(cfg, source.parent):
        if label == 'bundled_afo_excretion_factors':
            continue  # included in the framework software fingerprint
        if not any(path == a or (a.is_dir() and path.is_relative_to(a)) for a in assets):
            raise ValueError(f'Undeclared annual scientific input {label}: {path}')
    cfg = normalize_config(cfg)
    resolve_config_paths(cfg, source)
    feedlot_codes = parameters.get('feedlot_practice_codes', [])
    cfg.update({k: v for k, v in parameters.items() if k != 'feedlot_practice_codes'})
    validate_config(cfg)
    _validate_feedlot_practices(cfg.get('feedlot_bmp_cps') or [], feedlot_codes,
                                cfg.get('animal_operations'))
    logger = logging.getLogger('basin_bmp.inventory.annual')
    prepared = PreparedModelInputs(cfg, load_and_validate_all(cfg, logger), logger)
    shared = prepared._shared_payload()

    def evaluate(inventory, rng):
        return evaluate_annual_inventory(cfg, shared, inventory, rng, logger,
                                         feedlot_practice_codes=feedlot_codes)

    return evaluate
