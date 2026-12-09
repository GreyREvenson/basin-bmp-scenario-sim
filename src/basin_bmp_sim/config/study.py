"""Validate study configurations and resolve protected inputs before execution."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re

import yaml

from basin_bmp_sim.analysis.objectives import validate_objective
from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.paths import confined_child, validate_output_paths
from basin_bmp_sim.common.provenance import (
    _file_content_sha256, external_factory_source, scientific_software_manifest,
    snapshot_assets, sqlite_companions,
)
from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text
from basin_bmp_sim.config.analysis import PLOT_KINDS
from basin_bmp_sim.config.evaluation import evaluation_input_paths, parse_evaluation
from basin_bmp_sim.config.strategy import absolute_strategy_paths, strategy_sources
from basin_bmp_sim.outputs.inventory_sources import load_inventory_source


def _boolean(value, label):
    """Require an explicit Boolean configuration value.

    Parameters
    ----------
    value : bool
        Configuration flag requiring an actual Boolean rather than a truthy
        scalar.
    label : str
        Input/table label included in validation errors and diagnostics.

    Returns
    -------
    bool
        The unchanged Boolean input.
    """
    if type(value) is not bool:
        raise ValueError(f'{label} must be boolean')
    return value


def _workflow_options(cfg):
    """Validate workflow-specific execution and record-retention settings.

    Parameters
    ----------
    cfg : dict
        Study configuration containing execution workflow, optional streaming
        controls, and publication/analysis settings.

    Returns
    -------
    tuple
        Workflow name, GIS-export flag, and validated streaming options.
    """
    workflow = cfg.get('workflow', 'streaming')
    if workflow not in ('streaming', 'decoupled'):
        raise ValueError('workflow must be streaming or decoupled')
    if (workflow == 'decoupled' and 'streaming' in cfg) or (workflow == 'streaming' and 'gis_tables' in cfg):
        raise ValueError('Specify only options for the selected workflow')
    gis = _boolean(cfg.get('gis_tables', False), 'gis_tables')
    options = cfg.get('streaming', {})
    fields(options, set(), {'retention', 'workers', 'batch_size', 'quantile_sample_size',
                           'spatial', 'detail_ids', 'retain_metrics'}, 'streaming options')
    for key, low in (('workers', 1), ('batch_size', 1), ('quantile_sample_size', 0)):
        if key in options:
            integer(options[key], key, low)
    if 'spatial' in options:
        _boolean(options['spatial'], 'spatial')
    if options.get('retention', 'compact') not in ('summary', 'compact', 'detailed'):
        raise ValueError('Unknown retention mode')
    if 'detail_ids' in options:
        for i in list_value(options['detail_ids'], 'detail_ids'):
            integer(i, 'detail_id', 1)
    return workflow, gis, options


def _validate_analysis_options(analysis, metrics):
    """Validate study analysis settings against the declared metric schema.

    Parameters
    ----------
    analysis : dict
        Study analysis options, including targets, budget, objectives, or cost-
        effectiveness settings.
    metrics : sequence of MetricSpec
        Declared environmental metrics, including units, locations, and paired-
        baseline flags.
    """
    fields(analysis, set(), {'budget_usd', 'cost_effectiveness', 'objectives',
                            'scientific_comparability_confirmed', 'pareto_significant_digits'}, 'analysis options')
    if 'budget_usd' in analysis:
        finite(analysis['budget_usd'], 'budget_usd', nonnegative=True)
    if 'cost_effectiveness' in analysis:
        validate_objective(analysis['cost_effectiveness'], metrics, effectiveness=True)
    objectives = list_value(analysis.get('objectives', []), 'objectives')
    for spec in objectives:
        validate_objective(spec, metrics)
    _boolean(analysis.get('scientific_comparability_confirmed', False), 'scientific_comparability_confirmed')
    if 'pareto_significant_digits' in analysis:
        integer(analysis['pareto_significant_digits'], 'pareto_significant_digits', 1, 17)


def _validate_plot_options(plots, metrics):
    """Validate requested plot families and metric/location filters.

    Parameters
    ----------
    plots : dict
        Requested plot families and optional metric/location filters.
    metrics : sequence of MetricSpec
        Declared environmental metrics, including units, locations, and paired-
        baseline flags.
    """
    fields(plots, set(), {'kinds', 'metric', 'location'}, 'plot options')
    if 'kinds' in plots and not set(list_value(plots['kinds'], 'plot kinds', nonempty=True)) <= set(PLOT_KINDS):
        raise ValueError('Unknown plot kind')
    if not any(('metric' not in plots or m.name == plots['metric']) and
               ('location' not in plots or plots['location'] in m.location_ids) for m in metrics):
        raise ValueError('Plot metric/location is not declared')


def _expand_inline_strategy(row, defaults, base):
    # Explicit shallow replacement: no implicit recursive merging of
    # distributions, eligibility tables, or feature definitions.
    """Expand inline physical strategy defaults and resolve input paths.

    Parameters
    ----------
    row : dict
        One inline study strategy, including its display name and physical
        generation overrides.
    defaults : dict
        Study-level physical strategy defaults, shallowly overridden by each
        inline strategy.
    base : pathlib.Path
        Base directory used to resolve relative input paths.

    Returns
    -------
    dict
        Standalone strategy configuration with expanded practice shorthand and
        absolute paths.
    """
    physical = deepcopy({**defaults, **{k: v for k, v in row.items() if k != 'name'}})
    practices = list_value(physical.get('practices'), 'practices', nonempty=True)
    physical['practices'] = [{'cps': integer(v, 'cps', 1), 'weight': 1}
                             if type(v) is int else v for v in practices]
    # Explicit opt-in shorthand for a uniform eligibility universe.
    # Never infer eligibility from the scientific formulation.
    parcel_source = physical.get('parcel_source', {})
    if isinstance(parcel_source, dict) and parcel_source.get('default_eligible_cps') == 'selected_practices':
        if any(not isinstance(p, dict) or 'cps' not in p for p in physical['practices']):
            raise ValueError('Inline practice requires a CPS code')
        parcel_source['default_eligible_cps'] = [p['cps'] for p in physical['practices']]
    return absolute_strategy_paths(physical, base)


def prepare_study(source, root):
    """Validate and resolve a study plan without executing or writing it.

    Parameters
    ----------
    source : pathlib.Path
        Study YAML path; relative evaluator, strategy and saved-inventory paths
        are resolved from its parent directory.
    root : pathlib.Path
        Proposed study output directory, checked for overlap with protected
        inputs.

    Returns
    -------
    tuple
        Source bytes, analysis YAML bytes, prepared plan, declared asset paths,
        and evaluator factory identifier.
    """
    raw = source.read_bytes()
    cfg = decode_yaml(raw)
    fields(cfg, {'schema_version', 'evaluation', 'strategies'},
           {'workflow', 'streaming', 'gis_tables', 'analysis', 'plots', 'strategy_defaults'}, 'study')
    if integer(cfg['schema_version'], 'study schema') != 1:
        raise ValueError('Unsupported study schema')
    workflow, gis, options = _workflow_options(cfg)
    evaluation = (source.parent / text(cfg['evaluation'], 'evaluation')).resolve(strict=True)
    ev_raw = evaluation.read_bytes()
    ev = decode_yaml(ev_raw)
    evaluation_plan = parse_evaluation(ev)
    metrics, targets = evaluation_plan.metrics, evaluation_plan.targets
    if 'retain_metrics' in options:
        if options.get('retention', 'compact') != 'compact' or not set(list_value(options['retain_metrics'], 'retain_metrics')) <= {m.name for m in metrics}:
            raise ValueError('retain_metrics must select declared metrics in compact mode')
    analysis = cfg.get('analysis', {})
    _validate_analysis_options(analysis, metrics)
    plots = cfg.get('plots', {})
    _validate_plot_options(plots, metrics)

    inputs = {f'evaluation:{label}': path for label, path in evaluation_input_paths(ev, evaluation.parent).items()}
    protected = [source, evaluation, Path(__file__).resolve().parents[1], external_factory_source(ev['factory']), *inputs.values()]
    configs = {str(evaluation): sha256(ev_raw).hexdigest(), str(source): sha256(raw).hexdigest()}
    defaults = cfg.get('strategy_defaults', {})
    if not isinstance(defaults, dict):
        raise ValueError('strategy_defaults must be a mapping')
    entries, rows, names = [], [], set()
    for row in list_value(cfg['strategies'], 'strategies', nonempty=True):
        if not isinstance(row, dict) or 'name' not in row:
            raise ValueError('study strategy requires a name')
        name = text(row['name'], 'strategy name')
        # Case-insensitive uniqueness for portability; names also serve as folders.
        if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', name) or name.casefold() in names
                or re.fullmatch(r'CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]', name, re.I)):
            raise ValueError('Invalid or duplicate study strategy name')
        names.add(name.casefold())
        rel = f'runs/{name}'
        if 'inventory_source' in row:
            fields(row, {'name', 'inventory_source'}, set(), 'saved-inventory study strategy')
            if workflow != 'streaming':
                raise ValueError('inventory_source requires the streaming workflow')
            inventory_root = (source.parent / text(row['inventory_source'], 'inventory_source')).resolve(strict=True)
            saved = load_inventory_source(inventory_root)
            selected = saved.select_ids(evaluation_plan.experiment.inventory_ids
                                        if evaluation_plan.experiment is not None else None)
            entry = dict(name=name, inventory_source=str(inventory_root), directory=rel,
                         inventory_source_identity=saved.identity, inventory_ids=list(selected))
            inputs[f'inventories:{name}'] = inventory_root
            protected.append(inventory_root)
        elif 'strategy' in row:
            fields(row, {'name', 'strategy'}, set(), 'file-backed study strategy')
            strategy = (source.parent / text(row['strategy'], 'strategy')).resolve(strict=True)
            data = strategy.read_bytes()
            configs[str(strategy)] = sha256(data).hexdigest()
            physical = decode_yaml(data)
            protected.append(strategy)
            base = strategy.parent
            entry = dict(name=name, strategy=str(strategy), directory=rel)
        else:
            base = source.parent
            physical = _expand_inline_strategy(row, defaults, base)
            data = yaml.safe_dump(physical, sort_keys=False, allow_unicode=True)
            relative = f'strategy_configs/{name}.yaml'
            entry = dict(name=name, strategy=str(confined_child(root, relative)), directory=rel,
                         inline_strategy=data, inline_path=relative)
        if 'inventory_source' not in row:
            for path in strategy_sources(physical, base):
                protected.append(path)
                inputs[f'landscape:{name}:{path}'] = path
        entries.append(entry)
        rows.append(dict(name=name, stream_dir=rel) if workflow == 'streaming' else
                    dict(name=name, inventory_dir=f'{rel}/inventories', evaluation_dir=f'{rel}/evaluation'))
    if analysis.get('objectives') and (not analysis.get('scientific_comparability_confirmed') or len(rows) < 2):
        raise ValueError('Pareto comparison requires at least two scientifically comparable strategies and explicit confirmation')
    validate_output_paths([root], [*protected, *(p for x in inputs.values() for p in sqlite_companions(x))])
    analysis_cfg = dict(schema_version=1, strategies=rows, targets=targets, **analysis)
    analysis_raw = yaml.safe_dump(analysis_cfg, sort_keys=False).encode('utf-8')
    plan = dict(schema_version=1, kind='bmp_study_plan', workflow=workflow, evaluation=str(evaluation),
                strategies=entries, streaming=options, gis_tables=gis, plots=plots,
                configuration_sha256=configs, analysis_sha256=sha256(analysis_raw).hexdigest(),
                assets=snapshot_assets(inputs), software=scientific_software_manifest(ev['factory']))
    return raw, analysis_raw, plan, inputs, ev['factory']


def check_study_inputs(plan, inputs, factory):
    """Recheck configurations, saved inventories, assets and evaluator source.

    Parameters
    ----------
    plan : dict
        Prepared study plan containing input locations, configuration hashes,
        and asset identities.
    inputs : dict of str to pathlib.Path
        Expected scientific/landscape asset paths and saved inventory roots
        captured during study preparation.
    factory : str
        Evaluator factory import path in ``module:callable`` form.
    """
    evaluation = Path(plan['evaluation'])
    ev = decode_yaml(evaluation.read_bytes())
    current_assets = {f'evaluation:{label}': path for label, path in evaluation_input_paths(ev, evaluation.parent).items()}
    for row in plan['strategies']:
        if 'inventory_source' in row:
            inventory_root = Path(row['inventory_source'])
            saved = load_inventory_source(inventory_root)
            if saved.identity != row['inventory_source_identity']:
                raise ValueError('Saved inventory source changed; use a new output directory')
            current_assets[f'inventories:{row["name"]}'] = inventory_root
            continue
        strategy = Path(row['strategy'])
        physical = decode_yaml(strategy.read_bytes())
        for path in strategy_sources(physical, strategy.parent):
            current_assets[f'landscape:{row["name"]}:{path}'] = path
    if current_assets != inputs:
        raise ValueError('Study input references changed; use a new output directory')
    if (any(_file_content_sha256(Path(p)) != digest for p, digest in plan['configuration_sha256'].items())
            or snapshot_assets(inputs) != plan['assets']
            or scientific_software_manifest(factory) != plan['software']):
        raise ValueError('Study inputs or software changed; use a new output directory')
