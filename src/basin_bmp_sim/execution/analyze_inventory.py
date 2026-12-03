"""Analyze completed physical inventories and independent evaluations without rerunning models."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import sqlite3

import yaml

from basin_bmp_sim.analysis.inventory_decisions import decision_summary, implementation_summary, metric_value
from basin_bmp_sim.analysis.inventory_summary import statistics, summarize_metric_values, distribution
from basin_bmp_sim.analysis.pareto import pareto_flags
from basin_bmp_sim.analysis.uncertainty_experiment import parse_targets
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import decode_json, write_json
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text
from basin_bmp_sim.domain.inventory import validate_inventory
from basin_bmp_sim.execution.inventory_artifacts import inventory_source
from basin_bmp_sim.contracts.evaluation import validate_impacts, parse_metrics
from basin_bmp_sim.execution.evaluation import evaluation_seed, EVALUATION_SEED_POLICY
from basin_bmp_sim.interfaces.uncertainty import parse_experiment, experiment_evaluation_seed, EXPERIMENT_SEED_POLICY


def _read(path, expected=None):
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError(f'Artifact hash mismatch: {path}')
    return raw, digest


def _yaml(raw):
    return yaml.load(raw.decode('utf-8-sig'), Loader=_UniqueConfigLoader)


def _verified(path, digest):
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError(f'Missing artifact hash: {path}')
    return _read(path, digest)[0]


def _load_inventory(root):
    n, hashes, digest = inventory_source(root)
    manifest = decode_json(_verified(root / 'run_manifest.json', digest))
    snapshot = 'resolved_strategy.yaml' if 'resolved_strategy_sha256' in manifest else 'strategy.yaml'
    config = _yaml(_verified(root / snapshot, manifest['resolved_strategy_sha256' if snapshot.startswith('resolved') else 'strategy_sha256']))
    inventories = {}
    for i in range(1, n+1):
        name = f'inventory_{i}.json'
        inv = decode_json(_verified(root / name, hashes[name]))
        validate_inventory(inv)
        if inv['realization_id'] != i:
            raise ValueError('Inventory ID does not match filename')
        inventories[i] = inv
    return inventories, config, hashes, digest


def _load_evaluations(root, inventories, hashes, inventory_digest):
    raw, digest = _read(root / 'run_manifest.json')
    m = decode_json(raw)
    if (not isinstance(m, dict) or m.get('kind') != 'bmp_inventory_evaluation_ensemble' or m.get('status') != 'complete'
            or integer(m.get('schema_version'), 'evaluation schema') != 1
            or m.get('inventory_manifest_sha256') != inventory_digest):
        raise ValueError('Expected a complete evaluation of the specified inventory ensemble')
    cfg = _yaml(_verified(root / 'evaluation.yaml', m.get('evaluation_config_sha256')))
    metrics = parse_metrics(cfg['metrics'])
    if parse_metrics(m['metrics']) != metrics:
        raise ValueError('Evaluation metric declarations differ from configuration')
    seed = integer(cfg['evaluation_base_seed'], 'evaluation_base_seed', high=2**64-1)
    if seed != m.get('evaluation_base_seed') or cfg['factory'] != m.get('factory'):
        raise ValueError('Evaluation manifest configuration mismatch')
    exp = parse_experiment(cfg['experiment'], cfg.get('parameters', {})) if 'experiment' in cfg else None
    ids = exp.inventory_ids if exp and exp.inventory_ids is not None else tuple(inventories)
    if not set(ids) <= inventories.keys():
        raise ValueError('Evaluation references unknown inventory IDs')
    outer, repeats = (exp.parameter_sets, exp.replicates) if exp else (1, 1)
    if (m.get('seed_policy') != (EXPERIMENT_SEED_POLICY if exp else EVALUATION_SEED_POLICY)
            or m.get('completed_realizations') != len(ids) or m.get('requested_realizations') != len(ids)
            or (exp and (m.get('completed_evaluations') != len(ids)*outer*repeats
                         or m.get('requested_evaluations') != len(ids)*outer*repeats))):
        raise ValueError('Evaluation count or seed policy mismatch')
    if exp:
        record = fields(m.get('experiment'), {'design', 'inventory_ids', 'sampled_parameters'}, set(), 'experiment manifest')
        # JSON converts dataclass tuples into lists. Compare the stored design
        # with the configuration rather than rerunning historical random draws.
        if record['design'] != json.loads(json.dumps(asdict(exp))) or record['inventory_ids'] != list(ids):
            raise ValueError('Experiment manifest design mismatch')
        draws = fields(record['sampled_parameters'], {str(o) for o in range(1, outer+1)}, set(), 'sampled parameter sets')
        for values in draws.values():
            fields(values, set(exp.parameter_draws), set(), 'sampled parameters')
            for value in values.values():
                finite(value, 'sampled parameter')
    elif 'experiment' in m:
        raise ValueError('Unexpected experiment manifest')
    grid = {f'evaluation_{i}_{o}_{r}.json' if exp else f'evaluation_{i}.json': (i,o,r)
            for o in range(1, outer+1) for i in ids for r in range(1, repeats+1)}
    file_hashes = m.get('evaluation_sha256')
    if not isinstance(file_hashes, dict) or set(file_hashes) != set(grid) or {p.name for p in root.glob('evaluation_*.json')} != set(grid):
        raise ValueError('Evaluation file set does not match expected grid')
    _verified(root / 'summary.json', m.get('summary_sha256'))
    results = []
    for name, (i,o,r) in grid.items():
        row = decode_json(_verified(root / name, file_hashes[name]))
        required = {'schema_version','kind','realization_id','inventory_seed','evaluation_seed','bmp_count','total_cost_usd','values','inventory_sha256'}
        fields(row, required | ({'parameter_set_id','replicate_id'} if exp else set()), {'bmp_impacts'}, 'evaluation record')
        inv = inventories[i]
        expected_seed = experiment_evaluation_seed(seed,o,i,r) if exp else evaluation_seed(seed,i)
        if (integer(row['schema_version'], 'schema') != 1 or row['kind'] != 'bmp_inventory_evaluation'
                or integer(row['realization_id'], 'realization ID', 1) != i
                or row['inventory_sha256'] != hashes[f'inventory_{i}.json']
                or integer(row['inventory_seed'], 'inventory seed') != inv['seed']
                or integer(row['evaluation_seed'], 'evaluation seed') != expected_seed
                or integer(row['bmp_count'], 'BMP count') != inv['bmp_count']
                or row['total_cost_usd'] != inv['total_cost_usd']
                or (exp and (integer(row['parameter_set_id'], 'parameter set ID', 1) != o
                             or integer(row['replicate_id'], 'replicate ID', 1) != r))):
            raise ValueError(f'Evaluation identity or inventory mismatch: {name}')
        if row['total_cost_usd'] is not None:
            finite(row['total_cost_usd'], 'total cost', nonnegative=True)
        values = fields(row['values'], {s.name for s in metrics}, set(), 'metric values')
        for s in metrics:
            locations = fields(values[s.name], set(s.location_ids), set(), 'metric locations')
            for loc, entry in locations.items():
                fields(entry, {'scenario','baseline','change'} if s.paired_baseline else {'scenario'}, set(), 'metric quantities')
                for value in entry.values():
                    finite(value, 'metric value')
                if s.paired_baseline and entry['change'] != entry['scenario'] - entry['baseline']:
                    raise ValueError('Inconsistent paired change')
        if ('bmp_impacts' in row) != (cfg.get('trajectory') is not None):
            raise ValueError('Evaluation attribution declaration mismatch')
        if 'bmp_impacts' in row:
            validate_impacts(row['bmp_impacts'], inv, metrics, values)
        results.append(row)
    return results, metrics, digest, m


def _objective(spec, metrics, *, effectiveness=False):
    fields(spec, {'metric','location','quantity','direction'}, set(), 'objective')
    direction = spec['direction']
    if direction not in ('increase','decrease'):
        raise ValueError('Objective direction must be increase or decrease')
    parse_targets([dict(name='objective', metric=spec['metric'], location=spec['location'], quantity=spec['quantity'],
                        operator='>=', threshold=0)], metrics)
    if effectiveness and spec['quantity'] != 'change':
        raise ValueError('Cost effectiveness requires paired change')
    return spec


def _stream_row(name, root, cfg, budget, objectives):
    # Deferred import: the streaming runner also uses the common objective validator.
    from basin_bmp_sim.execution.stream_inventory import load_streaming_summary
    manifest, summary, digest = load_streaming_summary(root)
    metrics = parse_metrics(manifest['metrics'])
    targets = parse_targets(cfg.get('targets', []), metrics)
    effectiveness = _objective(cfg['cost_effectiveness'], metrics, effectiveness=True) if 'cost_effectiveness' in cfg else None
    # Summary-only records cannot answer new decision queries. Never silently
    # substitute the old targets or compute a partial result from retained rows.
    if (targets != manifest['targets'] or budget != manifest['budget_usd']
            or effectiveness != manifest['cost_effectiveness']):
        raise ValueError('Streaming analysis targets, budget and cost effectiveness must match the completed run')
    means = []
    for spec in objectives:
        _objective(spec, metrics)
        stat = summary['metrics'][spec['metric']][spec['location']][spec['quantity']]
        means.append(finite(stat.get('pooled', stat)['mean'], 'objective mean'))
    implementation = {k: summary[k] for k in ('n_inventories','bmp_count','total_cost_usd','stop_reasons','practices',
                                               'parcels','eligible_pairs','features','feature_pairs') if k in summary}
    row = {'name': name, 'stream_dir': str(root), 'stream_manifest_sha256': digest,
           'evaluated_implementation': implementation, 'metrics_schema': [asdict(m) for m in metrics],
           'metrics': summary['metrics'], 'decisions': summary['decisions'], 'objective_means': means,
           'retention': manifest['retention']}
    if 'distributions' in summary:
        row['distributions'] = summary['distributions']
    if 'trajectories' in summary:
        row['trajectories'] = summary['trajectories']
    if manifest['experiment'] is not None:
        row.update(experiment=manifest['experiment'], sampled_parameters=manifest['sampled_parameters'],
                   decisions_by_parameter_set=summary['decisions_by_parameter_set'])
    return row, metrics, digest


def analyze_strategies(config_path, output_path):
    """Analyze verified completed runs; comparisons are descriptive, never ID-paired."""
    source = Path(config_path).resolve(strict=True)
    out = Path(output_path).resolve()
    raw, config_digest = _read(source)
    cfg = _yaml(raw)
    fields(cfg, {'schema_version','strategies'}, {'targets','budget_usd','cost_effectiveness','objectives','scientific_comparability_confirmed','pareto_significant_digits'}, 'analysis configuration')
    if integer(cfg['schema_version'], 'analysis schema') != 1:
        raise ValueError('Unsupported analysis schema')
    confirm = cfg.get('scientific_comparability_confirmed', False)
    if type(confirm) is not bool:
        raise ValueError('scientific_comparability_confirmed must be boolean')
    budget = finite(cfg['budget_usd'], 'budget_usd', nonnegative=True) if 'budget_usd' in cfg else None
    sources, names = [], set()
    for spec in list_value(cfg['strategies'], 'strategies', nonempty=True):
        fields(spec, {'name'}, {'inventory_dir','evaluation_dir','stream_dir'}, 'strategy')
        if 'stream_dir' in spec:
            if 'inventory_dir' in spec or 'evaluation_dir' in spec:
                raise ValueError('Specify stream_dir or inventory_dir/evaluation_dir, not both')
        elif 'inventory_dir' not in spec:
            raise ValueError('Strategy requires inventory_dir or stream_dir')
        name = text(spec['name'], 'strategy name')
        if name in names:
            raise ValueError('Duplicate strategy name')
        names.add(name)
        inv = (source.parent / text(spec['inventory_dir'], 'inventory_dir')).resolve(strict=True) if 'inventory_dir' in spec else None
        ev = (source.parent / text(spec['evaluation_dir'], 'evaluation_dir')).resolve(strict=True) if 'evaluation_dir' in spec else None
        if 'stream_dir' in spec:
            ev = (source.parent / text(spec['stream_dir'], 'stream_dir')).resolve(strict=True)
        sources.append((name, inv, ev))
    validate_output_paths([out], [source, Path(__file__).resolve().parents[1], *(p for _,i,e in sources for p in (i,e))])
    if out.exists():
        raise ValueError('Analysis output must be a new file')
    if any(e is None for _,_,e in sources) and any(k in cfg for k in ('targets','cost_effectiveness','objectives')):
        raise ValueError('Decision configuration requires evaluation for every strategy')
    rows, checks, common_metrics = [], [], None
    verified_inventories, verified_evaluations, verified_streams = [], [], []
    objectives = list_value(cfg.get('objectives', []), 'objectives')
    if objectives and (not confirm or len(sources) < 2):
        raise ValueError('Pareto comparison requires at least two scientifically comparable strategies and explicit confirmation')
    for name, inv_dir, ev_dir in sources:
        if inv_dir is None:
            row, metrics, digest = _stream_row(name, ev_dir, cfg, budget, objectives)
            if common_metrics is None:
                common_metrics = metrics
            elif set(metrics) != set(common_metrics):
                raise ValueError('Strategy evaluation metric declarations must match')
            verified_streams.append((ev_dir, digest))
            rows.append(row)
            continue
        inv, strategy, hashes, digest = _load_inventory(inv_dir)
        row = {'name': name, 'inventory_dir': str(inv_dir), 'inventory_manifest_sha256': digest,
               'implementation': implementation_summary(list(inv.values()), strategy['parcels'], strategy['practices'], strategy.get('features', ()))}
        verified_inventories.append((inv_dir, (len(inv), hashes, digest)))
        if budget is not None:
            row['implementation_budget'] = decision_summary(list(inv.values()), [], budget)['within_budget']
        checks.append((inv_dir / 'run_manifest.json', digest))
        checks.extend((inv_dir / f, h) for f,h in hashes.items())
        if ev_dir is not None:
            results, metrics, ev_digest, manifest = _load_evaluations(ev_dir, inv, hashes, digest)
            verified_evaluations.append((ev_dir, set(manifest['evaluation_sha256'])))
            checks.append((ev_dir / 'evaluation.yaml', manifest['evaluation_config_sha256']))
            checks.append((ev_dir / 'summary.json', manifest['summary_sha256']))
            checks.append((ev_dir / 'run_manifest.json', ev_digest))
            checks.extend((ev_dir / f,h) for f,h in manifest['evaluation_sha256'].items())
            if common_metrics is None:
                common_metrics = metrics
            elif set(metrics) != set(common_metrics):
                raise ValueError('Strategy evaluation metric declarations must match')
            targets = parse_targets(cfg.get('targets', []), metrics)
            effectiveness = _objective(cfg['cost_effectiveness'], metrics, effectiveness=True) if 'cost_effectiveness' in cfg else None
            for spec in objectives:
                _objective(spec, metrics)
            evaluated = [inv[i] for i in sorted({r['realization_id'] for r in results})]
            row.update(evaluation_dir=str(ev_dir), evaluation_manifest_sha256=ev_digest,
                       factory=manifest['factory'], evaluated_inventory_ids=[v['realization_id'] for v in evaluated],
                       evaluated_implementation=implementation_summary(evaluated, strategy['parcels'], strategy['practices'], strategy.get('features', ())),
                       decisions=decision_summary(results, targets, budget, effectiveness),
                       metrics_schema=[asdict(m) for m in metrics],
                       metrics=summarize_metric_values(results, metrics))
            row['distributions'] = {m.name: {loc: {q: distribution(
                [r['values'][m.name][loc][q] for r in results], method='exact')
                for q in (('scenario', 'baseline', 'change') if m.paired_baseline else ('scenario',))}
                for loc in m.location_ids} for m in metrics}
            evaluation_summary = decode_json(_verified(ev_dir / 'summary.json', manifest['summary_sha256']))
            if 'trajectories' in evaluation_summary:
                row['trajectories'] = evaluation_summary['trajectories']
            if 'experiment' in manifest:
                row['uncertainty_metrics'] = evaluation_summary['metrics']
                row['experiment'] = manifest['experiment']
                outer_ids = sorted({r['parameter_set_id'] for r in results})
                row['decisions_by_parameter_set'] = {str(o): decision_summary([r for r in results if r['parameter_set_id']==o], targets, budget, effectiveness) for o in outer_ids}
            row['objective_means'] = [statistics([metric_value(r,s) for r in results])['mean'] for s in objectives]
        rows.append(row)
    frontier = None
    # Online and array reductions may differ in their last floating-point bits.
    # Quantize objective vectors consistently rather than introducing a
    # non-transitive pairwise tolerance. Keep unrounded statistics in the report.
    digits = integer(cfg['pareto_significant_digits'], 'pareto_significant_digits', 1, 17) if 'pareto_significant_digits' in cfg else (12 if verified_streams else None)
    if objectives:
        if any(r['evaluated_implementation']['total_cost_usd']['unknown'] for r in rows):
            raise ValueError('Pareto comparison requires known costs for every evaluated inventory')
        matrix = [[r['evaluated_implementation']['total_cost_usd']['known_cost_statistics']['mean'],
                   *(v if s['direction']=='decrease' else -v for v,s in zip(r['objective_means'],objectives))] for r in rows]
        if digits is not None:
            matrix = [[float(format(value, f'.{digits}g')) for value in vector] for vector in matrix]
        frontier = dict(zip((r['name'] for r in rows), pareto_flags(matrix)))
    # Do not publish a report after persistent changes to consumed artifacts.
    for p,h in checks:
        _verified(p,h)
    for inv_dir, snapshot in verified_inventories:
        if inventory_source(inv_dir) != snapshot:
            raise ValueError('Inventory artifacts changed during analysis')
    for ev_dir, names in verified_evaluations:
        if {p.name for p in ev_dir.glob('evaluation_*.json')} != names:
            raise ValueError('Evaluation artifacts changed during analysis')
    if verified_streams:
        from basin_bmp_sim.execution.stream_inventory import load_streaming_summary
        for stream_dir, digest in verified_streams:
            if load_streaming_summary(stream_dir)[2] != digest:
                raise ValueError('Streaming artifacts changed during analysis')
    _verified(source, config_digest)
    report = {'schema_version':1,'kind':'bmp_inventory_decision_report','configuration_sha256':config_digest,
              'strategies':rows,'targets':cfg.get('targets', []),'budget_usd':budget,
              'cost_effectiveness':cfg.get('cost_effectiveness'),
              'objectives':objectives,'pareto_nondominated':frontier,'pareto_significant_digits':digits,
              'scientific_comparability_confirmed':confirm,
              'interpretation':'Descriptive empirical results; strategy means are not paired or optimized. Repeated evaluations are dependent.'}
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out,report)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('configuration')
    parser.add_argument('output', help='New JSON report file')
    args = parser.parse_args(argv)
    try:
        print(analyze_strategies(args.configuration,args.output))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, yaml.YAMLError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
