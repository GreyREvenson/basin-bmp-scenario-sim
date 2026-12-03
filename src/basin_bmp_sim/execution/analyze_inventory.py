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
from basin_bmp_sim.outputs.inventories import inventory_source, load_inventories, _read, _yaml, _verified
from basin_bmp_sim.outputs.evaluations import load_evaluations
from basin_bmp_sim.outputs.streaming import load_streaming_summary
from basin_bmp_sim.config.analysis import validate_objective
from basin_bmp_sim.contracts.evaluation import validate_impacts, parse_metrics














def _stream_row(name, root, cfg, budget, objectives):
    manifest, summary, digest = load_streaming_summary(root)
    metrics = parse_metrics(manifest['metrics'])
    targets = parse_targets(cfg.get('targets', []), metrics)
    effectiveness = validate_objective(cfg['cost_effectiveness'], metrics, effectiveness=True) if 'cost_effectiveness' in cfg else None
    # Summary-only records cannot answer new decision queries. Never silently
    # substitute the old targets or compute a partial result from retained rows.
    if (targets != manifest['targets'] or budget != manifest['budget_usd']
            or effectiveness != manifest['cost_effectiveness']):
        raise ValueError('Streaming analysis targets, budget and cost effectiveness must match the completed run')
    means = []
    for spec in objectives:
        validate_objective(spec, metrics)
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
        inv, strategy, hashes, digest = load_inventories(inv_dir)
        row = {'name': name, 'inventory_dir': str(inv_dir), 'inventory_manifest_sha256': digest,
               'implementation': implementation_summary(list(inv.values()), strategy['parcels'], strategy['practices'], strategy.get('features', ()))}
        verified_inventories.append((inv_dir, (len(inv), hashes, digest)))
        if budget is not None:
            row['implementation_budget'] = decision_summary(list(inv.values()), [], budget)['within_budget']
        checks.append((inv_dir / 'run_manifest.json', digest))
        checks.extend((inv_dir / f, h) for f,h in hashes.items())
        if ev_dir is not None:
            results, metrics, ev_digest, manifest = load_evaluations(ev_dir, inv, hashes, digest)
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
            effectiveness = validate_objective(cfg['cost_effectiveness'], metrics, effectiveness=True) if 'cost_effectiveness' in cfg else None
            for spec in objectives:
                validate_objective(spec, metrics)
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
        from basin_bmp_sim.outputs.streaming import load_streaming_summary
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
