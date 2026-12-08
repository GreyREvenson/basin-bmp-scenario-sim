"""Analyze completed physical inventories and independent evaluations without rerunning models."""
from __future__ import annotations

import argparse
from pathlib import Path
import sqlite3
import sys

import yaml

from basin_bmp_sim.analysis.objectives import parse_targets, validate_objective
from basin_bmp_sim.analysis.strategy_comparison import (
    pareto_comparison, physical_strategy_row, retained_evaluation_fields, streaming_strategy_row,
)
from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.json_io import write_json
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.common.provenance import read_bytes_with_sha256, read_verified_bytes
from basin_bmp_sim.common.validation import fields, finite, integer, list_value, text
from basin_bmp_sim.contracts.evaluation import parse_metrics
from basin_bmp_sim.outputs.evaluations import load_evaluations, read_evaluation_summary, recheck_evaluation_files
from basin_bmp_sim.outputs.inventories import inventory_source, load_inventories
from basin_bmp_sim.outputs.streaming import load_streaming_summary


def _strategy_sources(strategies, directory):
    """Resolve distinct strategy result directories from an analysis configuration.

    Parameters
    ----------
    strategies : list of dict
        Named completed inventory/evaluation or streaming sources to compare.
    directory : pathlib.Path
        Analysis configuration directory used to resolve relative result paths.

    Returns
    -------
    list of tuple
        Ordered strategy name, inventory directory and evaluation/stream
        directory triples; a missing component is None.
    """
    sources, names = [], set()
    for spec in list_value(strategies, 'strategies', nonempty=True):
        fields(spec, {'name'}, {'inventory_dir', 'evaluation_dir', 'stream_dir'}, 'strategy')
        if 'stream_dir' in spec:
            if 'inventory_dir' in spec or 'evaluation_dir' in spec:
                raise ValueError('Specify stream_dir or inventory_dir/evaluation_dir, not both')
        elif 'inventory_dir' not in spec:
            raise ValueError('Strategy requires inventory_dir or stream_dir')
        name = text(spec['name'], 'strategy name')
        if name in names:
            raise ValueError('Duplicate strategy name')
        names.add(name)
        paths = {key: (directory / text(value, key)).resolve(strict=True)
                 for key, value in spec.items() if key != 'name'}
        sources.append((name, paths.get('inventory_dir'), paths.get('evaluation_dir', paths.get('stream_dir'))))
    return sources


def analyze_strategies(config_path, output_path):
    """Analyze verified completed runs; comparisons are descriptive, never ID-paired.

    Parameters
    ----------
    config_path : str or pathlib.Path
        Path to the workflow YAML configuration.
    output_path : str or pathlib.Path
        New JSON report destination, disjoint from configurations and completed
        run inputs.

    Returns
    -------
    pathlib.Path
        Published descriptive comparison report after rechecking input artifact
        identities.
    """
    source = Path(config_path).resolve(strict=True)
    out = Path(output_path).resolve()
    raw, config_digest = read_bytes_with_sha256(source)
    cfg = decode_yaml(raw)
    fields(cfg, {'schema_version', 'strategies'},
           {'targets', 'budget_usd', 'cost_effectiveness', 'objectives',
            'scientific_comparability_confirmed', 'pareto_significant_digits'}, 'analysis configuration')
    if integer(cfg['schema_version'], 'analysis schema') != 1:
        raise ValueError('Unsupported analysis schema')
    confirm = cfg.get('scientific_comparability_confirmed', False)
    if type(confirm) is not bool:
        raise ValueError('scientific_comparability_confirmed must be boolean')
    budget = finite(cfg['budget_usd'], 'budget_usd', nonnegative=True) if 'budget_usd' in cfg else None
    sources = _strategy_sources(cfg['strategies'], source.parent)
    input_paths = [path for _, inventory, evaluation in sources for path in (inventory, evaluation)]
    validate_output_paths([out], [source, Path(__file__).resolve().parents[1], *input_paths])
    if out.exists():
        raise ValueError('Analysis output must be a new file')
    if any(evaluation is None for _, _, evaluation in sources) and any(
            key in cfg for key in ('targets', 'cost_effectiveness', 'objectives')):
        raise ValueError('Decision configuration requires evaluation for every strategy')
    objectives = list_value(cfg.get('objectives', []), 'objectives')
    if objectives and (not confirm or len(sources) < 2):
        raise ValueError('Pareto comparison requires at least two scientifically comparable strategies and explicit confirmation')

    rows = []
    common_metrics = None
    verified_inventories, verified_evaluations, verified_streams = [], [], []
    for name, inv_dir, ev_dir in sources:
        if inv_dir is None:
            manifest, summary, digest = load_streaming_summary(ev_dir)
            metrics = parse_metrics(manifest['metrics'])
            verified_streams.append((ev_dir, digest))
        else:
            inventories, strategy, hashes, digest = load_inventories(inv_dir)
            row = physical_strategy_row(name, inv_dir, digest, inventories, strategy, budget)
            verified_inventories.append((inv_dir, (len(inventories), hashes, digest)))
            if ev_dir is None:
                rows.append(row)
                continue
            results, metrics, digest, manifest = load_evaluations(ev_dir, inventories, hashes, digest)
            summary = read_evaluation_summary(ev_dir, manifest)
            verified_evaluations.append((ev_dir, manifest, digest))

        if common_metrics is None:
            common_metrics = set(metrics)
        elif set(metrics) != common_metrics:
            raise ValueError('Strategy evaluation metric declarations must match')
        targets = parse_targets(cfg.get('targets', []), metrics)
        effectiveness = (validate_objective(cfg['cost_effectiveness'], metrics, effectiveness=True)
                         if 'cost_effectiveness' in cfg else None)
        for objective in objectives:
            validate_objective(objective, metrics)
        if inv_dir is None:
            row = streaming_strategy_row(name, ev_dir, digest, manifest, summary, metrics,
                                         targets, budget, effectiveness, objectives)
        else:
            row.update(retained_evaluation_fields(ev_dir, digest, inventories, strategy, results, metrics,
                                                  manifest, summary, targets, budget, effectiveness, objectives))
        rows.append(row)

    digits = (integer(cfg['pareto_significant_digits'], 'pareto_significant_digits', 1, 17)
              if 'pareto_significant_digits' in cfg else (12 if verified_streams else None))
    frontier = pareto_comparison(rows, objectives, digits)

    # Recheck all artifact identities and file sets after computing the report.
    for inv_dir, snapshot in verified_inventories:
        if inventory_source(inv_dir) != snapshot:
            raise ValueError('Inventory artifacts changed during analysis')
    for ev_dir, manifest, digest in verified_evaluations:
        recheck_evaluation_files(ev_dir, manifest, digest)
    for stream_dir, digest in verified_streams:
        if load_streaming_summary(stream_dir)[2] != digest:
            raise ValueError('Streaming artifacts changed during analysis')
    read_verified_bytes(source, config_digest)
    report = {
        'schema_version': 1,
        'kind': 'bmp_inventory_decision_report',
        'configuration_sha256': config_digest,
        'strategies': rows,
        'targets': cfg.get('targets', []),
        'budget_usd': budget,
        'cost_effectiveness': cfg.get('cost_effectiveness'),
        'objectives': objectives,
        'pareto_nondominated': frontier,
        'pareto_significant_digits': digits,
        'scientific_comparability_confirmed': confirm,
        'interpretation': 'Descriptive empirical results; strategy means are not paired or optimized. Repeated evaluations are dependent.',
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, report)
    return out


def main(argv=None):
    """Parse analysis CLI arguments and publish a completed comparison report.

    Parameters
    ----------
    argv : sequence of str or None, optional
        Command-line arguments; None uses the process command line.

    Returns
    -------
    int
        Zero on success; argument or validation failures terminate through
        argparse.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('configuration')
    parser.add_argument('output', help='New JSON report file')
    args = parser.parse_args(argv)
    try:
        print(analyze_strategies(args.configuration, args.output))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, yaml.YAMLError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
