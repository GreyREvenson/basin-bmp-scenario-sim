"""Optional annual water-quality evaluation of a fixed physical BMP inventory.

The core framework does not import this adapter unless selected by a user.
Only response draws are made here: no placement, design or economic sampling.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
import logging
import numpy as np
from pathlib import Path

from basin_bmp_sim.bmp.practice_registry import design_family
from basin_bmp_sim.common.io import read_config
from basin_bmp_sim.common.validation import fields, integer, list_value
from basin_bmp_sim.config.loading import load_and_validate_all
from basin_bmp_sim.config.settings import normalize_config, resolve_config_paths, scientific_config
from basin_bmp_sim.config.validation.configuration import validate_config
from basin_bmp_sim.domain.inventory import validate_inventory, validate_design_dimensions
from basin_bmp_sim.domain.landscape import fingerprint_upstream
from basin_bmp_sim.execution.input_provenance import scientific_input_references
from basin_bmp_sim.implementation.bmp_designs import BMPDesign
from basin_bmp_sim.implementation.coupled_generator import sample_bmp_response
from basin_bmp_sim.implementation.coupled_replay import CoupledPlacementRecord
from basin_bmp_sim.implementation.placement_selection import PlacementChoice
from basin_bmp_sim.science.formulations.annual_realization import AnnualModelRealization
from basin_bmp_sim.science.model_context import ScenarioModelContext
from basin_bmp_sim.science.random_streams import scientific_stream, POLICY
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
    if d['family'] == 'feature':
        if cps not in ctx.feedlot_bmp_cps:
            raise ValueError('Annual model supports feature designs only for configured feedlot practices')
        operations = afo_hosts[pid]
        if len(operations) != 1:
            raise ValueError('Feature-specific feedlot evaluation requires exactly one AFO at its host')
        operation = operations[0]
        if record['feature_id'] != str(operation['afo_id']):
            raise ValueError('Feature ID must match configured AFO ID')
        area = d['metadata'].get('area_ha')
        if area is None or not np.isclose(area, float(operation['feedlot_area_ha']), rtol=1e-8, atol=1e-9):
            raise ValueError('Feature area must match configured feedlot area')
        idx = ctx.pid_to_index[pid]
        # Native feedlot response targets the complete facility source, not
        # the parcel's background load. Physical quantities remain untouched.
        return PlacementChoice(idx, pid, cps), BMPDesign('infield', (), ((idx, 1.),), float(ctx.parcel_area_ha[idx]))
    if d['family'] != family:
        raise ValueError(f'Inventory design family does not match native CPS {cps}')
    try:
        idx = ctx.pid_to_index[pid]
        treated = tuple((ctx.pid_to_index[t['pid']], float(t['fraction'])) for t in d['treated'])
    except KeyError as exc:
        raise ValueError(f'Inventory parcel ID is absent from the annual model: {exc.args[0]}') from exc
    meta = d['metadata']
    quantity = float(d['cost_quantity_ha'])
    if family == 'wetland':
        # The native accounting record uses comma-delimited IDs.
        ids = [str(ctx.parcel_ids[i]) for i, _ in treated]
        if any(',' in p or p.strip() != p for p in ids):
            raise ValueError('Wetland parcel IDs cannot contain commas or surrounding whitespace')
    validate_design_dimensions(family, meta, quantity, idx, treated, ctx.parcel_ids,
                               ctx.parcel_area_ha, ctx.parcel_perim_m, ctx.parcel_up_idxs)
    return PlacementChoice(idx, pid, cps), BMPDesign(family, tuple(meta.items()), treated, quantity)


def _outlet_loads(ctx, rates):
    """Compute modeled delivered annual mass (kg/yr), not observed outlet means."""
    delivered = defaultdict(lambda: defaultdict(float))
    _accumulate_delivered_bmp_reductions(ctx, [
        (i, rates[i] * float(ctx.parcel_area_ha[i])) for i in range(len(ctx.parcel_ids))
    ], delivered)
    return delivered


def evaluate_annual_inventory(cfg, shared, inventory, rng, logger, *, feedlot_practice_codes=None, attributed_impacts=False):
    """Evaluate one fixed inventory with a newly initialized scientific context."""
    validate_inventory(inventory)
    # Prepared data are read-only; mutable realization arrays belong to ctx.
    ctx = ScenarioModelContext(deepcopy(cfg), shared, logger, seed=0)
    if "landscape_sha256" in inventory and inventory["landscape_sha256"] != fingerprint_upstream(
            ctx.parcel_ids, ctx.parcel_area_ha, ctx.parcel_perim_m, ctx.parcel_up_idxs):
        raise ValueError("Inventory landscape fingerprint does not match the annual model")
    ctx.rng = rng
    ctx.scientific_seed = int(rng.integers(0, 2**64, dtype=np.uint64))
    _validate_feedlot_practices(ctx.feedlot_bmp_cps,
                                [] if feedlot_practice_codes is None else feedlot_practice_codes,
                                ctx.afo_inputs)
    afo_hosts = defaultdict(list)
    for op in (ctx.afo_inputs or {}).get('operations', []):
        afo_hosts[str(op['pid'])].append(op)
    pairs = [(r['pid'], r['cps']) for r in inventory['placements']]
    if len(set(pairs)) != len(pairs):
        raise ValueError('Annual model supports only one placement per host and CPS')
    plans = [_physical_placement(ctx, record, afo_hosts) for record in inventory['placements']]
    model = AnnualModelRealization.initialize(ctx, logger)
    baseline = _outlet_loads(ctx, model.baseline_load_rates)
    impacts = []
    for record, (choice, design) in zip(inventory["placements"], plans):
        identity = (choice.pid, choice.cps, "feature", record["feature_id"]) if "feature_id" in record else (choice.pid, choice.cps, "parcel")
        efficiencies, failed, scale = sample_bmp_response(ctx, choice.cps, identity=identity)
        placement = CoupledPlacementRecord(choice, design, efficiencies, failed, scale)
        with scientific_stream(ctx, "bmp_recovery", *identity):
            pending = model.apply_placement(placement, inventory['realization_id'])
        # No economic sampling: complete the scientific accounting transaction.
        # Its internal cost record is discarded, not exposed as an inventory cost.
        if attributed_impacts:
            previous = {p: {oid: model.delivered_reductions[p][oid] for oid in ctx.outlet_oids}
                        for p in ctx.pollutants}
        model.complete_placement(pending, 0.0)
        if attributed_impacts:
            impacts.append({'placement_id': record['placement_id'], 'changes': {
                f'{p}_export': {str(oid): previous[p][oid] - model.delivered_reductions[p][oid]
                                for oid in ctx.outlet_oids} for p in ctx.pollutants}})
    scenario = _outlet_loads(ctx, model.load_rates)
    values = {f'{pol}_export': {str(oid): {'baseline': baseline[pol][oid],
                                         'scenario': scenario[pol][oid]}
                              for oid in ctx.outlet_oids} for pol in ctx.pollutants}
    return (values, impacts) if attributed_impacts else values


def create_evaluator(parameters, input_files):
    """Prepare the optional native model formulation using resolved assets.

    ``input_files.model_config`` is the formulation YAML. The file-based runners
    discover its scientific assets, fingerprint them and pass resolved paths.
    Direct API callers must pass the resolved scientific assets themselves.
    """
    fields(parameters, set(), {'bmp_fail_rate', 'bmp_fail_reduction', 'feedlot_practice_codes'}, 'annual evaluator parameters')
    if 'model_config' not in input_files:
        raise ValueError('Annual evaluator requires input_files.model_config')
    source = Path(input_files['model_config']).resolve(strict=True)
    cfg = scientific_config(read_config(source))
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
    prepared = PreparedModelInputs(cfg, load_and_validate_all(cfg, logger, include_strategy=False), logger)
    shared = prepared._shared_payload()

    def evaluate(inventory, rng):
        return evaluate_annual_inventory(cfg, shared, inventory, rng, logger,
                                         feedlot_practice_codes=feedlot_codes)

    def evaluate_with_impacts(inventory, rng):
        return evaluate_annual_inventory(cfg, shared, inventory, rng, logger,
                                         feedlot_practice_codes=feedlot_codes, attributed_impacts=True)

    evaluate.evaluate_with_impacts = evaluate_with_impacts
    evaluate.rng_policy = POLICY
    evaluate.metric_specs = [
        {"name": f"{p}_export", "unit": "kg/yr", "spatial_support": "outlet",
         "location_ids": list(map(str, shared["outlet_oids"])), "temporal_support": "annual",
         "paired_baseline": True}
        for p in shared["pollutants"]
    ]
    return evaluate
