"""Run a collection of independent strategies and report their completed results.

This is orchestration only: the underlying simulation and analysis contracts
remain authoritative. A study has one shared scientific evaluation definition.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import sys

import yaml

from basin_bmp_sim.analysis.uncertainty_experiment import parse_targets
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import decode_json
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text
from basin_bmp_sim.config.analysis import validate_objective
from basin_bmp_sim.execution.analyze_inventory import analyze_strategies
from basin_bmp_sim.common.provenance import snapshot_assets
from basin_bmp_sim.execution.evaluate_inventory import evaluate_ensemble
from basin_bmp_sim.execution.generate_inventory import generate_inventories
from basin_bmp_sim.common.provenance import _file_content_sha256
from basin_bmp_sim.common.provenance import external_factory_source
from basin_bmp_sim.common.provenance import scientific_software_manifest
from basin_bmp_sim.common.provenance import sqlite_companions
from basin_bmp_sim.config.evaluation import evaluation_input_paths
from basin_bmp_sim.analysis.reporting.inventory_figures import KINDS, plot_report
from basin_bmp_sim.execution.stream_inventory import _publish, _publish_bytes, stream_ensemble
from basin_bmp_sim.contracts.evaluation import parse_metrics
from basin_bmp_sim.config.evaluation import parse_evaluation
from basin_bmp_sim.config.strategy import absolute_strategy_paths
from basin_bmp_sim.config.strategy import strategy_sources


def _yaml(raw):
    return yaml.load(raw.decode('utf-8-sig'), Loader=_UniqueConfigLoader)


def _digest(raw):
    return sha256(raw).hexdigest()


def _child(root, relative):
    """Require study-owned paths, with no symlink redirections."""
    p = root / relative
    if p.resolve() != p or root not in p.parents:
        raise ValueError(f'Unsafe study output path: {p}')
    return p


def _boolean(value, label):
    if type(value) is not bool:
        raise ValueError(f'{label} must be boolean')
    return value


def prepare_study(source, root):
    """Validate and resolve a study plan without executing or writing it."""
    raw = source.read_bytes()
    cfg = _yaml(raw)
    fields(cfg, {'schema_version', 'evaluation', 'strategies'},
           {'workflow', 'streaming', 'gis_tables', 'analysis', 'plots', 'strategy_defaults'}, 'study')
    if integer(cfg['schema_version'], 'study schema') != 1:
        raise ValueError('Unsupported study schema')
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
    evaluation = (source.parent / text(cfg['evaluation'], 'evaluation')).resolve(strict=True)
    ev_raw = evaluation.read_bytes()
    ev = _yaml(ev_raw)
    evaluation_plan = parse_evaluation(ev)
    metrics, targets = evaluation_plan.metrics, evaluation_plan.targets
    if 'retain_metrics' in options:
        if options.get('retention', 'compact') != 'compact' or not set(list_value(options['retain_metrics'], 'retain_metrics')) <= {m.name for m in metrics}:
            raise ValueError('retain_metrics must select declared metrics in compact mode')
    analysis = cfg.get('analysis', {})
    fields(analysis, set(), {'budget_usd', 'cost_effectiveness', 'objectives',
                            'scientific_comparability_confirmed', 'pareto_significant_digits'}, 'analysis options')
    if 'budget_usd' in analysis:
        finite(analysis['budget_usd'], 'budget_usd', nonnegative=True)
    if 'cost_effectiveness' in analysis:
        validate_objective(analysis['cost_effectiveness'], metrics, effectiveness=True)
    objectives = list_value(analysis.get('objectives', []), 'objectives')
    for spec in objectives:
        validate_objective(spec, metrics)
    comparable = _boolean(analysis.get('scientific_comparability_confirmed', False), 'scientific_comparability_confirmed')
    if 'pareto_significant_digits' in analysis:
        integer(analysis['pareto_significant_digits'], 'pareto_significant_digits', 1, 17)
    plots = cfg.get('plots', {})
    fields(plots, set(), {'kinds', 'metric', 'location'}, 'plot options')
    if 'kinds' in plots and not set(list_value(plots['kinds'], 'plot kinds', nonempty=True)) <= set(KINDS):
        raise ValueError('Unknown plot kind')
    if not any(('metric' not in plots or m.name == plots['metric']) and
               ('location' not in plots or plots['location'] in m.location_ids) for m in metrics):
        raise ValueError('Plot metric/location is not declared')

    inputs = {f'evaluation:{label}': path for label, path in evaluation_input_paths(ev, evaluation.parent).items()}
    protected = [source, evaluation, Path(__file__).resolve().parents[1], external_factory_source(ev['factory']), *inputs.values()]
    configs = {str(evaluation): _digest(ev_raw), str(source): _digest(raw)}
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
        if 'strategy' in row:
            fields(row, {'name', 'strategy'}, set(), 'file-backed study strategy')
            strategy = (source.parent / text(row['strategy'], 'strategy')).resolve(strict=True)
            data = strategy.read_bytes()
            configs[str(strategy)] = _digest(data)
            physical = _yaml(data)
            protected.append(strategy)
            base = strategy.parent
            entry = dict(name=name, strategy=str(strategy), directory=rel)
        else:
            # Explicit shallow replacement: no implicit recursive merging of
            # distributions, eligibility tables, or feature definitions.
            physical = deepcopy({**defaults, **{k: v for k, v in row.items() if k != 'name'}})
            base = source.parent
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
            physical = absolute_strategy_paths(physical, base)
            data = yaml.safe_dump(physical, sort_keys=False, allow_unicode=True)
            relative = f'strategy_configs/{name}.yaml'
            entry = dict(name=name, strategy=str(_child(root, relative)), directory=rel,
                         inline_strategy=data, inline_path=relative)
        for path in strategy_sources(physical, base):
            protected.append(path)
            inputs[f'landscape:{name}:{path}'] = path
        entries.append(entry)
        rows.append(dict(name=name, stream_dir=rel) if workflow == 'streaming' else
                    dict(name=name, inventory_dir=f'{rel}/inventories', evaluation_dir=f'{rel}/evaluation'))
    if objectives and (not comparable or len(rows) < 2):
        raise ValueError('Pareto comparison requires at least two scientifically comparable strategies and explicit confirmation')
    validate_output_paths([root], [*protected, *(p for x in inputs.values() for p in sqlite_companions(x))])
    analysis_cfg = dict(schema_version=1, strategies=rows, targets=targets, **analysis)
    analysis_raw = yaml.safe_dump(analysis_cfg, sort_keys=False).encode('utf-8')
    plan = dict(schema_version=1, kind='bmp_study_plan', workflow=workflow, evaluation=str(evaluation),
                strategies=entries, streaming=options, gis_tables=gis, plots=plots,
                configuration_sha256=configs, analysis_sha256=_digest(analysis_raw),
                assets=snapshot_assets(inputs), software=scientific_software_manifest(ev['factory']))
    return raw, analysis_raw, plan, inputs, ev['factory']


def _check_inputs(plan, inputs, factory):
    evaluation = Path(plan['evaluation'])
    ev = _yaml(evaluation.read_bytes())
    current_assets = {f'evaluation:{label}': path for label, path in evaluation_input_paths(ev, evaluation.parent).items()}
    for row in plan['strategies']:
        strategy = Path(row['strategy'])
        physical = _yaml(strategy.read_bytes())
        for path in strategy_sources(physical, strategy.parent):
            current_assets[f'landscape:{row["name"]}:{path}'] = path
    if current_assets != inputs:
        raise ValueError('Study input references changed; use a new output directory')
    if (any(_file_content_sha256(Path(p)) != digest for p, digest in plan['configuration_sha256'].items())
            or snapshot_assets(inputs) != plan['assets']
            or scientific_software_manifest(factory) != plan['software']):
        raise ValueError('Study inputs or software changed; use a new output directory')


def _check_inline_strategies(root, plan):
    for row in plan['strategies']:
        if 'inline_path' in row and _child(root, row['inline_path']).read_bytes() != row['inline_strategy'].encode('utf-8'):
            raise ValueError('Inline strategy snapshot differs from study plan')


def _manifest_paths(plan):
    for row in plan['strategies']:
        rel = row['directory']
        if plan['workflow'] == 'streaming':
            yield f'{rel}/run_manifest.json'
        else:
            yield f'{rel}/inventories/run_manifest.json'
            yield f'{rel}/evaluation/run_manifest.json'


def run_study(study_path, output_dir, *, resume=False, workers=None):
    """Run all configured strategies sequentially, with within-run parallelism."""
    source = Path(study_path).resolve(strict=True)
    root = Path(output_dir).resolve()
    raw, analysis_raw, plan, inputs, factory = prepare_study(source, root)
    workflow = plan['workflow']
    if workflow != 'streaming' and (resume or workers is not None):
        raise ValueError('Resume and worker overrides are available for streaming studies only')
    if workers is not None:
        integer(workers, 'workers', 1)
    if resume:
        if not root.is_dir() or not _child(root, 'study_plan.json').is_file():
            raise ValueError('No study checkpoint to resume')
        if _child(root, 'study_manifest.json').exists():
            _completed(root)
        if (decode_json(_child(root, 'study_plan.json').read_bytes()) != plan
                or _child(root, 'study.yaml').read_bytes() != raw
                or _child(root, 'analysis.yaml').read_bytes() != analysis_raw):
            raise ValueError('Study plan or inputs differ; use a new output directory')
    else:
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise ValueError('Study output directory must be new or empty')
        root.mkdir(parents=True, exist_ok=True)
        _publish_bytes(_child(root, 'study.yaml'), raw)
        _publish_bytes(_child(root, 'analysis.yaml'), analysis_raw)
        for row in plan['strategies']:
            if 'inline_path' in row:
                path = _child(root, row['inline_path'])
                path.parent.mkdir(parents=True, exist_ok=True)
                _publish_bytes(path, row['inline_strategy'].encode('utf-8'))
        _publish(_child(root, 'study_plan.json'), plan)
    _check_inline_strategies(root, plan)
    analysis = _yaml(analysis_raw)
    runs = {}
    for row in plan['strategies']:
        _check_inputs(plan, inputs, factory)
        _check_inline_strategies(root, plan)
        path = _child(root, row['directory'])
        print(f"Study strategy: {row['name']}", flush=True)
        if workflow == 'streaming':
            options = dict(plan['streaming'])
            if workers is not None:
                options['workers'] = workers
            stream_ensemble(row['strategy'], plan['evaluation'], path,
                            resume=resume and path.exists() and any(path.iterdir()),
                            budget_usd=analysis.get('budget_usd'), cost_effectiveness=analysis.get('cost_effectiveness'),
                            **options)
        else:
            generate_inventories(row['strategy'], path / 'inventories', gis_tables=plan['gis_tables'])
            evaluate_ensemble(plan['evaluation'], path / 'inventories', path / 'evaluation')
        rel = row['directory']
        children = [f'{rel}/run_manifest.json'] if workflow == 'streaming' else [
            f'{rel}/inventories/run_manifest.json', f'{rel}/evaluation/run_manifest.json']
        for child in children:
            manifest_raw = _child(root, child).read_bytes()
            if decode_json(manifest_raw).get('status') != 'complete':
                raise ValueError(f'Strategy did not complete: {row["name"]}')
            runs[child] = _digest(manifest_raw)
    _check_inputs(plan, inputs, factory)
    _check_inline_strategies(root, plan)
    if (decode_json(_child(root, 'study_plan.json').read_bytes()) != plan
            or _child(root, 'study.yaml').read_bytes() != raw
            or _child(root, 'analysis.yaml').read_bytes() != analysis_raw):
        raise ValueError('Study configuration snapshots changed during execution')
    if runs != {p: _file_content_sha256(_child(root, p)) for p in _manifest_paths(plan)}:
        raise ValueError('Strategy manifests changed during study execution')
    manifest = dict(schema_version=1, kind='bmp_study', status='complete',
                    plan_sha256=_file_content_sha256(_child(root, 'study_plan.json')),
                    study_sha256=_digest(raw), analysis_sha256=_digest(analysis_raw),
                    runs=runs)
    destination = _child(root, 'study_manifest.json')
    _publish(destination, manifest)
    return destination


def _completed(root):
    plan_path = _child(root, 'study_plan.json')
    raw = plan_path.read_bytes()
    plan = decode_json(raw)
    manifest_path = _child(root, 'study_manifest.json')
    if not manifest_path.is_file():
        raise ValueError('Study has not completed; no study manifest')
    manifest = decode_json(manifest_path.read_bytes())
    if (plan.get('kind') != 'bmp_study_plan' or plan.get('schema_version') != 1
            or manifest.get('kind') != 'bmp_study' or manifest.get('schema_version') != 1
            or manifest.get('status') != 'complete' or manifest.get('plan_sha256') != _digest(raw)
            or manifest.get('study_sha256') != _file_content_sha256(_child(root, 'study.yaml'))
            or manifest.get('analysis_sha256') != plan['analysis_sha256']
            or manifest['analysis_sha256'] != _file_content_sha256(_child(root, 'analysis.yaml'))
            or manifest['runs'] != {p: _file_content_sha256(_child(root, p)) for p in _manifest_paths(plan)}):
        raise ValueError('Expected verified complete study; study artifacts differ')
    _check_inline_strategies(root, plan)
    return plan, manifest


def report_study(study_dir, output_dir=None):
    """Analyze and plot an already completed study, without scientific execution."""
    root = Path(study_dir).resolve(strict=True)
    plan, manifest = _completed(root)
    out = _child(root, 'report') if output_dir is None else Path(output_dir).resolve()
    validate_output_paths([out], [_child(root, p) for p in ('runs', 'strategy_configs', 'study.yaml', 'study_plan.json',
                                                           'study_manifest.json', 'analysis.yaml')]
                          + [Path(__file__).resolve().parents[1]])
    if out.exists():
        raise ValueError('Study report directory must be new')
    # Avoid a partial analysis directory merely because reporting is not installed.
    import matplotlib  # noqa: F401
    report = analyze_strategies(_child(root, 'analysis.yaml'), out / 'decision_report.json')
    index = plot_report(report, out / 'figures', **plan['plots'])
    if _completed(root) != (plan, manifest):
        raise ValueError('Study changed during reporting')
    result = out / 'report_manifest.json'
    _publish(result, dict(schema_version=1, kind='bmp_study_report', status='complete',
                          study_manifest_sha256=_file_content_sha256(_child(root, 'study_manifest.json')),
                          decision_report_sha256=_file_content_sha256(report), plot_index_sha256=_file_content_sha256(index)))
    return result


def run_main(argv=None):
    parser = argparse.ArgumentParser(description='Execute all strategies in a study.')
    parser.add_argument('study')
    parser.add_argument('output_dir')
    parser.add_argument('--resume', action='store_true', help='Resume streaming studies')
    parser.add_argument('--workers', type=int, help='Override streaming worker count')
    args = parser.parse_args(argv)
    try:
        print(run_study(args.study, args.output_dir, resume=args.resume, workers=args.workers))
    except (OSError, ValueError, KeyError, TypeError, ImportError, sqlite3.Error, yaml.YAMLError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    return 0


def report_main(argv=None):
    parser = argparse.ArgumentParser(description='Analyze a completed study and generate its plots.')
    parser.add_argument('study_dir')
    parser.add_argument('--output-dir', help='New report directory (default: STUDY_DIR/report)')
    args = parser.parse_args(argv)
    try:
        print(report_study(args.study_dir, args.output_dir))
    except (OSError, ValueError, KeyError, TypeError, ImportError, sqlite3.Error, yaml.YAMLError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('run', 'report'))
    args = list(sys.argv[1:] if argv is None else argv)
    command = parser.parse_args(args[:1]).command
    return (run_main if command == 'run' else report_main)(args[1:])


if __name__ == '__main__':
    sys.exit(main())
