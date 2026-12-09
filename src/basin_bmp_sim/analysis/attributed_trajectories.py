"""Report original-order scientific sequences or explicitly attributed BMP paths."""
from bisect import bisect_right
from basin_bmp_sim.analysis import attributed_response_grids
from basin_bmp_sim.analysis.objectives import metric_value, target_attained
from basin_bmp_sim.common.validation import fields, finite, integer, list_value


def parse_trajectory(config, metrics, targets):
    """Validate optional per-BMP trajectory and response-grid settings.

    Parameters
    ----------
    config : dict or None
        Unvalidated trajectory budget, sample-size and response-grid
        settings; None disables trajectories.
    metrics : sequence of MetricSpec
        Declared scalar metrics, including units, spatial locations and
        paired-baseline support.
    targets : sequence of dict
        Validated named environmental thresholds with metric, location,
        quantity and inclusive comparison operator.

    Returns
    -------
    dict or None
        Validated trajectory settings, or None when attribution is not
        requested.
    """
    if config is None:
        return None
    fields(config, set(), {'budgets_usd', 'sample_size', 'response_grids', 'envelope_sample_size', 'history'}, 'trajectory configuration')
    history = config.get('history', 'sample')
    if history not in ('sample', 'all'):
        raise ValueError('Trajectory history must be sample or all')
    budgets = [finite(x, 'trajectory budget', nonnegative=True)
               for x in list_value(config.get('budgets_usd', []), 'trajectory budgets')]
    if budgets != sorted(set(budgets)):
        raise ValueError('Trajectory budgets must be strictly increasing')
    if not any(m.paired_baseline for m in metrics):
        raise ValueError('Trajectories require paired metrics')
    if budgets and ((not targets and not config.get('response_grids')) or any(t['quantity'] not in ('change', 'scenario') or
                    not next(m.paired_baseline for m in metrics if m.name == t['metric']) for t in targets)):
        raise ValueError('Trajectory budgets require targets on paired scenario/change metrics')
    return {'history': history, 'budgets_usd': budgets, 'sample_size': integer(config.get('sample_size', 20), 'trajectory sample size', 0, 1000),
            'response_grids': attributed_response_grids.parse_grids(config, metrics, targets, budgets),
            'envelope_sample_size': integer(config.get('envelope_sample_size', 1000), 'envelope sample size', 1, 10000)}


def trajectory(inventory, row):
    """Build a path from actual declared states or cumulative attributed changes.

    Parameters
    ----------
    inventory : dict
        Validated physical inventory containing ordered placements, their
        costs and treatment designs.
    row : dict
        One verified scientific evaluation or strategy-summary record.

    Returns
    -------
    dict
        Original-order costs and signed changes with explicit semantics. A
        supplied diagnostic sequence represents actual model states in this
        order; it does not justify arbitrary subsets or reordered inventories.
    """
    changes = {m: {loc: [0.] for loc, q in locations.items() if 'change' in q}
               for m, locations in row['values'].items() if any('change' in q for q in locations.values())}
    sequence = row.get('diagnostics', {}).get('sequence')
    if sequence is not None and len(sequence) != len(inventory['placements']):
        raise ValueError('Scientific sequence must cover every original-order placement')
    costs = [0.]
    for position, placement in enumerate(inventory['placements']):
        cost = placement['cost_usd']
        costs.append(None if cost is None or costs[-1] is None else finite(costs[-1] + cost, 'cumulative cost'))
        for name, locations in changes.items():
            for location, curve in locations.items():
                if sequence is None:
                    value = curve[-1] + row['bmp_impacts'][position]['changes'][name][location]
                else:
                    value = sequence[position]['scenario'][name][location] - row['values'][name][location]['baseline']
                curve.append(finite(value, 'cumulative change'))
    return {'realization_id': row['realization_id'], 'parameter_set_id': row.get('parameter_set_id', 1),
            'replicate_id': row.get('replicate_id', 1), 'cost_usd': costs, 'changes': changes,
            'semantics': 'sequential_model_states' if sequence is not None else 'attributed_changes',
            'baseline': {name: {location: row['values'][name][location]['baseline'] for location in locations}
                         for name, locations in changes.items()},
            'reference_values': row.get('diagnostics', {}).get('reference_values', {})}


def update(state, config, inventory, row, targets):
    """Accumulate declared original-order paths and affordable-prefix counts.

    Parameters
    ----------
    state : dict
        Mutable accumulated analysis state; callers retain it across
        successive evaluations.
    config : dict or None
        Validated trajectory settings returned by parse_trajectory; None
        leaves state unchanged.
    inventory : dict
        Validated physical inventory containing ordered placements, their
        costs and treatment designs.
    row : dict
        One verified scientific evaluation or strategy-summary record.
    targets : sequence of dict
        Validated named environmental thresholds with metric, location,
        quantity and inclusive comparison operator.
    """
    if config is None:
        return
    path = trajectory(inventory, row)
    state['n'] = state.get('n', 0) + 1
    semantics = state.setdefault('semantics_counts', {})
    semantics[path['semantics']] = semantics.get(path['semantics'], 0) + 1
    if config.get('response_grids'):
        attributed_response_grids.update(state.setdefault('response_grids', {}), config, path, row)
    sample = state.setdefault('sample', [])
    # Keep the lexicographically earliest IDs regardless of loop order or workers.
    key = lambda p: (p['realization_id'], p['parameter_set_id'], p['replicate_id'])
    if config.get('history', 'sample') == 'all':
        sample.append(path)
    elif config['sample_size'] and (len(sample) < config['sample_size'] or key(path) < key(sample[-1])):
        sample.append(path)
        sample.sort(key=key)
        del sample[config['sample_size']:]
    counts = state.setdefault('budget_counts', {t['name']: [[0, 0] for _ in config['budgets_usd']] for t in targets})
    for j, budget in enumerate(config['budgets_usd']):
        costs = path['cost_usd']
        # Unknown costs make the affordable prefix uncertain; never treat them as zero.
        if costs[-1] is None:
            for t in targets:
                counts[t['name']][j][1] += 1
            continue
        k = bisect_right(costs, budget) - 1
        for t in targets:
            value = path['changes'][t['metric']][t['location']][k]
            if k == len(costs) - 1:
                # Use the actual final response, avoiding cancellation at inclusive thresholds.
                value = metric_value(row, t)
            elif t['quantity'] == 'scenario':
                value += row['values'][t['metric']][t['location']]['baseline']
            counts[t['name']][j][0] += int(target_attained(value, t))


def report(state, config, targets):
    """Publish path histories, their scientific meaning and prefix summaries.

    Parameters
    ----------
    state : dict
        Mutable accumulated analysis state; callers retain it across
        successive evaluations.
    config : dict
        Validated trajectory, response-grid or analysis settings for this
        operation.
    targets : sequence of dict
        Validated named environmental thresholds with metric, location,
        quantity and inclusive comparison operator.

    Returns
    -------
    dict
        Full or sampled original-order paths, budget counters and optional
        normalized grids with explicit sequence/attribution semantics.
    """
    n = state['n']
    counts = state['semantics_counts']
    semantics = next(iter(counts)) if len(counts) == 1 else 'mixed'
    interpretations = {
        'sequential_model_states': 'Actual model states after each prefix in the original saved order; arbitrary subsets or changed order require reevaluation.',
        'attributed_changes': 'Attributed changes, not independently simulated partial inventories; arbitrary subsets or changed order require reevaluation.',
        'mixed': 'Paths mix declared actual model states and attributed contributions; inspect each path semantics. Arbitrary subsets or changed order require reevaluation.',
    }
    paths = sorted(state['sample'], key=lambda path: (path['realization_id'], path['parameter_set_id'], path['replicate_id']))
    return {'kind': 'inventory_trajectories', 'ordering': 'saved_inventory_order',
            'semantics': semantics, 'semantics_counts': counts,
            'interpretation': interpretations[semantics] + ' Budget uses the last affordable prefix.',
            'history': config.get('history', 'sample'), 'n_evaluations': n, 'sample': paths,
            'n_retained_paths': len(paths), 'budgets_usd': config['budgets_usd'],
            'targets': targets, **({'response_grids': attributed_response_grids.report(state['response_grids'], config)} if config.get('response_grids') else {}),
            'budget_attainment': {name: [dict(attained=y, unknown=u, fraction_lower=y/n,
                  fraction_upper=(y+u)/n) for y, u in target_counts] for name, target_counts in state['budget_counts'].items()}}
