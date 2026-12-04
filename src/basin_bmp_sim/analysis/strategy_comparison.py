"""Construct strategy comparison rows from verified inventories, evaluations and summaries."""
from collections import defaultdict
from dataclasses import asdict

from basin_bmp_sim.analysis.inventory_decisions import decision_summary, implementation_summary
from basin_bmp_sim.analysis.inventory_summary import distribution, statistics, summarize_metric_values
from basin_bmp_sim.analysis.objectives import metric_value, signed_benefit
from basin_bmp_sim.analysis.pareto import pareto_flags
from basin_bmp_sim.common.validation import finite


def physical_strategy_row(name, inventory_dir, manifest_sha256, inventories, strategy, budget):
    """Describe implementation over the full set of physical inventories."""
    records = list(inventories.values())
    row = {
        'name': name,
        'inventory_dir': str(inventory_dir),
        'inventory_manifest_sha256': manifest_sha256,
        'implementation': implementation_summary(
            records, strategy['parcels'], strategy['practices'], strategy.get('features', ()),
        ),
    }
    if budget is not None:
        row['implementation_budget'] = decision_summary(records, [], budget)['within_budget']
    return row


def _exact_distributions(results, metrics):
    distributions = {}
    for metric in metrics:
        quantities = ('scenario', 'baseline', 'change') if metric.paired_baseline else ('scenario',)
        distributions[metric.name] = {
            location: {
                quantity: distribution([row['values'][metric.name][location][quantity] for row in results],
                                       method='exact')
                for quantity in quantities
            }
            for location in metric.location_ids
        }
    return distributions


def retained_evaluation_fields(evaluation_dir, manifest_sha256, inventories, strategy, results, metrics,
                               manifest, evaluation_summary, targets, budget, effectiveness, objectives):
    """Summarize each evaluated inventory once and all of its retained responses."""
    evaluated_ids = sorted({row['realization_id'] for row in results})
    evaluated = [inventories[realization_id] for realization_id in evaluated_ids]
    row = {
        'evaluation_dir': str(evaluation_dir),
        'evaluation_manifest_sha256': manifest_sha256,
        'factory': manifest['factory'],
        'evaluated_inventory_ids': [inventory['realization_id'] for inventory in evaluated],
        'evaluated_implementation': implementation_summary(
            evaluated, strategy['parcels'], strategy['practices'], strategy.get('features', ()),
        ),
        'decisions': decision_summary(results, targets, budget, effectiveness),
        'metrics_schema': [asdict(metric) for metric in metrics],
        'metrics': summarize_metric_values(results, metrics),
        'distributions': _exact_distributions(results, metrics),
    }
    if 'trajectories' in evaluation_summary:
        row['trajectories'] = evaluation_summary['trajectories']
    if 'experiment' in manifest:
        row['uncertainty_metrics'] = evaluation_summary['metrics']
        row['experiment'] = manifest['experiment']
        by_parameter_set = defaultdict(list)
        for result in results:
            by_parameter_set[result['parameter_set_id']].append(result)
        row['decisions_by_parameter_set'] = {
            str(parameter_set): decision_summary(by_parameter_set[parameter_set], targets, budget, effectiveness)
            for parameter_set in sorted(by_parameter_set)
        }
    row['objective_means'] = [
        statistics([metric_value(result, spec) for result in results])['mean'] for spec in objectives
    ]
    return row


def streaming_strategy_row(name, stream_dir, manifest_sha256, manifest, summary, metrics, targets,
                           budget, effectiveness, objectives):
    """Describe the evaluated population using the completed run's aggregate statistics."""
    # A completed summary can answer only the decision queries recorded by its run.
    if (targets != manifest['targets'] or budget != manifest['budget_usd']
            or effectiveness != manifest['cost_effectiveness']):
        raise ValueError('Streaming analysis targets, budget and cost effectiveness must match the completed run')
    means = []
    for spec in objectives:
        statistic = summary['metrics'][spec['metric']][spec['location']][spec['quantity']]
        means.append(finite(statistic.get('pooled', statistic)['mean'], 'objective mean'))
    implementation_keys = (
        'n_inventories', 'bmp_count', 'total_cost_usd', 'stop_reasons', 'practices',
        'parcels', 'eligible_pairs', 'features', 'feature_pairs',
    )
    row = {
        'name': name,
        'stream_dir': str(stream_dir),
        'stream_manifest_sha256': manifest_sha256,
        'evaluated_implementation': {key: summary[key] for key in implementation_keys if key in summary},
        'metrics_schema': [asdict(metric) for metric in metrics],
        'metrics': summary['metrics'],
        'decisions': summary['decisions'],
        'objective_means': means,
        'retention': manifest['retention'],
    }
    if 'distributions' in summary:
        row['distributions'] = summary['distributions']
    if 'trajectories' in summary:
        row['trajectories'] = summary['trajectories']
    if manifest['experiment'] is not None:
        row.update(experiment=manifest['experiment'], sampled_parameters=manifest['sampled_parameters'],
                   decisions_by_parameter_set=summary['decisions_by_parameter_set'])
    return row


def pareto_comparison(rows, objectives, digits):
    """Compare mean evaluated costs and environmental objectives, retaining exact ties."""
    if not objectives:
        return None
    matrix = []
    for row in rows:
        costs = row['evaluated_implementation']['total_cost_usd']
        if costs['unknown']:
            raise ValueError('Pareto comparison requires known costs for every evaluated inventory')
        vector = [costs['known_cost_statistics']['mean']]
        vector.extend(-signed_benefit(value, spec) for value, spec in zip(row['objective_means'], objectives))
        if digits is not None:
            # Compare transitive, consistently rounded vectors while reporting the unrounded means.
            vector = [float(format(value, f'.{digits}g')) for value in vector]
        matrix.append(vector)
    return dict(zip((row['name'] for row in rows), pareto_flags(matrix)))
