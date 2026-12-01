"""Render model-independent decision-report graphics without rerunning science."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys

from basin_bmp_sim.common.json_io import decode_json, write_json
from basin_bmp_sim.common.paths import validate_output_paths

KINDS = ('trajectory', 'distribution', 'budget', 'variance', 'tradeoff', 'effectiveness', 'conditional')
_COMPONENTS = {'between_parameter_sets': 'Parameter sets', 'between_inventories': 'Inventories',
               'parameter_inventory_interaction': 'Interaction', 'within_combination': 'Within combination'}


def plot_report(report_path, output_dir, *, kinds=None, metric=None, location=None):
    """Create SVGs from a completed analysis report; return a plot index path.

    Plotting is optional and deliberately outside simulation/checkpoint state.
    No missing data are imputed; figures identify the estimand and sample.
    """
    source = Path(report_path).resolve(strict=True)
    out = Path(output_dir).resolve()
    validate_output_paths([out], [source, Path(__file__).resolve().parents[1]])
    if out.exists():
        raise ValueError('Plot output directory must be new')
    raw = source.read_bytes()
    report = decode_json(raw)
    if report.get('kind') != 'bmp_inventory_decision_report' or report.get('schema_version') != 1:
        raise ValueError('Expected an independent strategy decision report')
    kinds = set(KINDS if kinds is None else kinds)
    if not kinds <= set(KINDS):
        raise ValueError('Unknown plot kind')
    # Import lazily; generation, evaluation and analysis remain dependency-light.
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_svg import FigureCanvasSVG
    import numpy as np

    rows = report['strategies']
    out.mkdir(parents=True)
    index = []

    def selected(name, loc):
        return (metric is None or name == metric) and (location is None or loc == location)

    def unit(row, name):
        return next(m['unit'] for m in row['metrics_schema'] if m['name'] == name)

    def figure():
        fig = Figure(figsize=(7.5, 4.7), layout='constrained')
        FigureCanvasSVG(fig)
        return fig, fig.subplots()

    def save(fig, ax, kind, title, xlabel, ylabel, **details):
        ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
        ax.grid(alpha=.18)
        filename = f'{len(index)+1:04d}_{kind}.svg'
        fig.savefig(out / filename, format='svg', metadata={'Date': None})
        fig.clear()
        index.append(dict(file=filename, kind=kind, title=title, **details))

    def label(name, loc, q, u):
        return f'{name} / {loc} — {q} ({u})'

    for row in rows:
        strategy = row['name']
        tr = row.get('trajectories')
        if tr:
            if 'trajectory' in kinds and tr['sample']:
                first = tr['sample'][0]['changes']
                for name, locations in first.items():
                    for loc in locations:
                        if not selected(name, loc):
                            continue
                        for axis in ('count', 'cost'):
                            paths = [p for p in tr['sample'] if axis == 'count' or None not in p['cost_usd']]
                            if not paths:
                                continue
                            fig, ax = figure()
                            for p in paths:
                                y = p['changes'][name][loc]
                                x = range(len(y)) if axis == 'count' else p['cost_usd']
                                ax.plot(x, y, alpha=.55)
                            ax.axhline(0, color='gray', linewidth=.7)
                            save(fig, ax, 'trajectory', f'{strategy}: attributed change ({len(paths)} selected paths)',
                                 'BMP count' if axis == 'count' else 'Cumulative implementation cost (USD)',
                                 label(name, loc, 'change', unit(row, name)), strategy=strategy,
                                 metric=name, location=loc, axis=axis, interpretation=tr['interpretation'],
                                 sample_selection='Earliest evaluation IDs, not a random sample')
        if 'distribution' in kinds:
            for name, locations in row.get('distributions', {}).items():
                for loc, quantities in locations.items():
                    if not selected(name, loc):
                        continue
                    for q, h in quantities.items():
                        fig, ax = figure()
                        edges, counts = h['edges'], h['counts']
                        if edges[0] == edges[-1]:
                            ax.vlines(edges[0], 0, 1, linewidth=3)
                            ax.scatter(edges[0], 1)
                        else:
                            ax.stairs(np.asarray(counts)/h['sample_size'], edges, fill=True, alpha=.55)
                        for t in report.get('targets', []):
                            if (t['metric'], t['location'], t['quantity']) == (name, loc, q):
                                ax.axvline(t['threshold'], linestyle='--', label=t['name'])
                        if ax.get_legend_handles_labels()[0]:
                            ax.legend()
                        save(fig, ax, 'distribution', f'{strategy}: {h["method"]} histogram (n={h["sample_size"]})',
                             label(name, loc, q, unit(row, name)), 'Fraction in bin', strategy=strategy,
                             metric=name, location=loc, quantity=q, histogram_method=h['method'])
        if 'variance' in kinds:
            for name, locations in row.get('uncertainty_metrics', row.get('metrics', {})).items():
                for loc, quantities in locations.items():
                    if not selected(name, loc):
                        continue
                    for q, stats in quantities.items():
                        if 'variance' not in stats:
                            continue
                        fig, ax = figure()
                        components = stats['variance']['components']
                        ax.bar([_COMPONENTS[k] for k in components], list(components.values()))
                        ax.tick_params(axis='x', labelrotation=20)
                        save(fig, ax, 'variance', f'{strategy}: descriptive finite-ensemble variance',
                             label(name, loc, q, unit(row, name)), f'Variance ({unit(row, name)})²',
                             strategy=strategy, metric=name, location=loc, quantity=q)
        if 'conditional' in kinds:
            conditional = row.get('decisions_by_parameter_set', {})
            for t in report.get('targets', []):
                if not conditional or not selected(t['metric'], t['location']):
                    continue
                ids = sorted(conditional, key=int)
                fig, ax = figure()
                ax.bar(ids, [conditional[i]['targets'][t['name']]['fraction_lower'] for i in ids])
                ax.set_ylim(0, 1.05)
                save(fig, ax, 'conditional', f'{strategy}: {t["name"]} by parameter set',
                     'Parameter set ID', 'Empirical attainment fraction', strategy=strategy, target=t)

    if 'budget' in kinds:
        import json
        grouped = {}
        for row in rows:
            tr = row.get('trajectories')
            if not tr or not tr['budgets_usd']:
                continue
            for target in tr['targets']:
                if selected(target['metric'], target['location']):
                    grouped.setdefault(json.dumps(target, sort_keys=True), []).append((row, tr, target))
        for group in grouped.values():
            fig, ax = figure()
            for row, tr, target in group:
                bounds = tr['budget_attainment'][target['name']]
                x = tr['budgets_usd']
                lo, hi = ([r[k] for r in bounds] for k in ('fraction_lower', 'fraction_upper'))
                line, = ax.plot(x, lo, marker='o', label=row['name'])
                if hi != lo:
                    ax.fill_between(x, lo, hi, color=line.get_color(), alpha=.2)
            ax.legend()
            ax.set_ylim(-.03, 1.03)
            save(fig, ax, 'budget', f'{target["name"]}: attainment at attributed prefixes',
                 'Budget (USD)', 'Empirical attainment fraction', target=target,
                 strategies=[r['name'] for r, _, _ in group],
                 interpretation=tr['interpretation'] + ' Shading shows unknown-cost bounds, not confidence intervals.')

    def cost(row):
        c = row.get('evaluated_implementation', {}).get('total_cost_usd', {})
        return c['known_cost_statistics']['mean'] if c.get('known') and not c.get('unknown') else None

    if 'tradeoff' in kinds:
        objectives = report.get('objectives', [])
        frontier = report.get('pareto_nondominated') or {}
        # Pareto membership is defined in the full objective space, not by these projections.
        for j, spec in enumerate(objectives):
            name, loc, q = (spec[k] for k in ('metric', 'location', 'quantity'))
            eligible = [r for r in rows if cost(r) is not None and 'objective_means' in r]
            if not eligible or not selected(name, loc):
                continue
            fig, ax = figure()
            for r in eligible:
                x, y = cost(r), r['objective_means'][j]
                ax.scatter(x, y, marker='o' if frontier.get(r['name']) else 'x')
                ax.annotate(r['name'], (x, y), xytext=(4, 4), textcoords='offset points')
            save(fig, ax, 'tradeoff', 'Strategy objectives (circle = full-space nondominated)',
                 'Mean implementation cost (USD)', label(name, loc, q, unit(eligible[0], name)), objective=spec)
        for t in report.get('targets', []):
            if not selected(t['metric'], t['location']):
                continue
            eligible = [r for r in rows if cost(r) is not None and t['name'] in r.get('decisions', {}).get('targets', {})]
            if not eligible:
                continue
            fig, ax = figure()
            for r in eligible:
                x, y = cost(r), r['decisions']['targets'][t['name']]['fraction_lower']
                ax.scatter(x, y)
                ax.annotate(r['name'], (x, y), xytext=(4, 4), textcoords='offset points')
            ax.set_ylim(-.03, 1.03)
            save(fig, ax, 'tradeoff', f'Strategy cost versus attainment: {t["name"]}',
                 'Mean implementation cost (USD)', 'Empirical attainment fraction', target=t)
    if 'effectiveness' in kinds:
        spec = report.get('cost_effectiveness')
        if spec and selected(spec['metric'], spec['location']):
            eligible = [(r, r.get('decisions', {}).get('cost_effectiveness', {}).get('cost_per_beneficial_unit')) for r in rows]
            eligible = [(r, s) for r, s in eligible if s is not None]
            if eligible:
                fig, ax = figure()
                ax.bar([r['name'] for r, s in eligible], [s['mean'] for r, s in eligible])
                ax.tick_params(axis='x', labelrotation=20)
                save(fig, ax, 'effectiveness', 'Mean cost per beneficial unit (known costs, positive benefits only)',
                     'Strategy', f'USD / {unit(eligible[0][0], spec["metric"])}', definition=spec,
                     included_evaluations={r['name']: s['n'] for r,s in eligible})
    if source.read_bytes() != raw:
        raise ValueError('Decision report changed during plotting')
    write_json(out / 'plot_index.json', {'schema_version': 1, 'kind': 'bmp_decision_plots',
        'report_sha256': sha256(raw).hexdigest(), 'plots': index,
        'interpretation': 'Descriptive results, not confidence intervals. Missing plots indicate unavailable or unselected data.'})
    return out / 'plot_index.json'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report')
    parser.add_argument('output_dir')
    parser.add_argument('--kind', action='append', choices=KINDS, help='Repeat to select plot types')
    parser.add_argument('--metric')
    parser.add_argument('--location')
    args = parser.parse_args(argv)
    try:
        print(plot_report(args.report, args.output_dir, kinds=args.kind, metric=args.metric, location=args.location))
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
