"""Serializable online statistics for independent, balanced experiments.

Storage depends on the metric/support, parameter-set and spatial domain sizes,
not the number of inventories or conditional repetitions. Optional pooled
quantiles use a bounded, deterministic reservoir; no independence-based
confidence intervals are inferred from running moments.
"""
from collections import Counter
import json
import math
from hashlib import sha256

import numpy as np

from basin_bmp_sim.common.validation import finite
from basin_bmp_sim.analysis.inventory_decisions import metric_value
from basin_bmp_sim.analysis.inventory_summary import distribution


def _add(moment, value):
    value = finite(value, 'streaming observation')
    if not moment:
        moment[:] = [1, value, 0., value, value]
        return
    n, mean, m2, lo, hi = moment
    delta = value - mean
    mean += delta / (n + 1)
    moment[:] = [n + 1, finite(mean, 'mean'), finite(m2 + delta * (value - mean), 'M2'),
                 min(lo, value), max(hi, value)]


def _stats(moment):
    if not moment:
        return None
    n, mean, m2, lo, hi = moment
    return {'n': n, 'mean': mean, 'sample_sd': math.sqrt(max(0., m2)/(n-1)) if n > 1 else None,
            'minimum': lo, 'maximum': hi}


def _count(mapping, key, amount=1):
    mapping[key] = mapping.get(key, 0) + amount


def _key(*items):
    return json.dumps(items, separators=(',', ':'), ensure_ascii=False)


def _hit(row, target):
    value = metric_value(row, target)
    return value <= target['threshold'] if target['operator'] == '<=' else value >= target['threshold']


def _decision(state, row, targets, budget, effectiveness):
    """Store counts, including unknown budget status, not individual decisions."""
    _count(state, 'n')
    hits = {t['name']: _hit(row, t) for t in targets}
    for name, hit in hits.items():
        _count(state.setdefault('targets', {}), name, int(hit))
    if hits:
        _count(state, 'all_targets', int(all(hits.values())))
    if budget is not None:
        cost = row['total_cost_usd']
        within = None if cost is None else cost <= budget
        _count(state, 'budget_yes', int(within is True))
        _count(state, 'budget_unknown', int(within is None))
        for name, hit in hits.items():
            pair = state.setdefault('joint', {}).setdefault(name, [0, 0])
            pair[0] += int(hit and within is True)
            pair[1] += int(hit and within is None)
        if hits:
            _count(state, 'joint_all_yes', int(all(hits.values()) and within is True))
            _count(state, 'joint_all_unknown', int(all(hits.values()) and within is None))

    if effectiveness is not None:
        sign = 1 if effectiveness['direction'] == 'increase' else -1
        benefit = sign * metric_value(row, effectiveness)
        cost = row['total_cost_usd']
        e = state.setdefault('effectiveness', {'positive': 0, 'nonpositive': 0, 'unknown': 0, 'ratios': []})
        e['positive'] += int(benefit > 0)
        e['nonpositive'] += int(benefit <= 0)
        e['unknown'] += int(benefit > 0 and cost is None)
        if benefit > 0 and cost is not None:
            _add(e['ratios'], cost/benefit)


def _decision_report(state, targets, budget, effectiveness):
    n = state['n']
    def bounds(yes, unknown=0):
        return {'n': n, 'attained': yes, 'unknown': unknown,
                'fraction_lower': yes/n, 'fraction_upper': (yes+unknown)/n}
    result = {'n_evaluations': n, 'targets': {t['name']: bounds(state['targets'][t['name']]) for t in targets}}
    if targets:
        result['all_targets'] = bounds(state['all_targets'])
    if budget is not None:
        result.update(budget_usd=budget, within_budget=bounds(state['budget_yes'], state['budget_unknown']),
                      joint_budget_targets={name: bounds(*pair) for name, pair in state.get('joint', {}).items()})
        if targets:
            result['joint_budget_all_targets'] = bounds(state['joint_all_yes'], state['joint_all_unknown'])
    if effectiveness is not None:
        e = state['effectiveness']
        result['cost_effectiveness'] = {'definition': effectiveness, 'positive_benefit': e['positive'],
                                        'nonpositive_benefit': e['nonpositive'], 'unknown_cost_positive_benefit': e['unknown'],
                                        'cost_per_beneficial_unit': _stats(e['ratios'])}
    return result


def new_state():
    return {'n': 0, 'bmp_count': [], 'cost': [], 'stops': {}, 'spatial': {},
            'practices': {}, 'metrics': {}, 'decisions': {}, 'conditional': {}}


def _reservoir(sample, value, n, capacity):
    """Uniform reservoir, keyed by observation index, independent of model RNG."""
    if len(sample) < capacity:
        sample.append(value)
    else:
        # Rejection avoids modulo bias. A separate hash namespace ensures the
        # statistical diagnostic never consumes scientific random numbers.
        limit = (1 << 256) - ((1 << 256) % n)
        attempt = 0
        while True:
            draw = int.from_bytes(sha256(f'stream-reservoir-v1:{n}:{attempt}'.encode()).digest(), 'big')
            if draw < limit:
                break
            attempt += 1
        j = draw % n
        if j < capacity:
            sample[j] = value


def update(state, inventory, rows, metrics, targets, budget, spatial, practice_codes, quantile_sample_size=0, effectiveness=None):
    """Consume exactly one inventory and its complete balanced scientific grid."""
    state['n'] += 1
    _add(state['bmp_count'], inventory['bmp_count'])
    if inventory['total_cost_usd'] is not None:
        _add(state['cost'], inventory['total_cost_usd'])
    _count(state['stops'], inventory['stop_reason'])
    placements = inventory['placements']
    counts = Counter(p['cps'] for p in placements)
    for cps in practice_codes:
        entry = state['practices'].setdefault(str(cps), {'count': [], 'occurrences': 0})
        _add(entry['count'], counts[cps])
        entry['occurrences'] += int(counts[cps] > 0)
    if spatial:
        events = set()
        for p in placements:
            pid, cps, fid = p['pid'], p['cps'], p.get('feature_id')
            events.update((_key('host', pid), _key('pair', pid, cps)))
            if fid is not None:
                events.update((_key('feature', fid), _key('feature_pair', fid, cps)))
            events.update(_key('treated', t['pid']) for t in p['design']['treated'] if t['fraction'] > 0)
        for event in events:
            _count(state['spatial'], event)
    # Rows are ordered by parameter set then replicate for this inventory.
    for row in rows:
        _decision(state['decisions'], row, targets, budget, effectiveness)
        _decision(state['conditional'].setdefault(str(row.get('parameter_set_id', 1)), {}), row, targets, budget, effectiveness)
    for m in metrics:
        for loc in m.location_ids:
            for quantity in ('scenario', 'baseline', 'change') if m.paired_baseline else ('scenario',):
                entry = state['metrics'].setdefault(_key(m.name, loc, quantity),
                    {'pooled': [], 'outer': {}, 'cell_means': [], 'inventory_means': [], 'within_m2': 0.})
                cells = {}
                for row in rows:
                    o = str(row.get('parameter_set_id', 1))
                    value = row['values'][m.name][loc][quantity]
                    _add(entry['pooled'], value)
                    if quantile_sample_size:
                        _reservoir(entry.setdefault('sample', []), value, entry['pooled'][0], quantile_sample_size)
                    _add(entry['outer'].setdefault(o, []), value)
                    _add(cells.setdefault(o, []), value)
                inventory_mean = []
                for cell in cells.values():
                    _add(entry['cell_means'], cell[1])
                    _add(inventory_mean, cell[1])
                    entry['within_m2'] = finite(entry['within_m2'] + cell[2], 'within M2')
                _add(entry['inventory_means'], inventory_mean[1])


def report(state, resolved, metrics, targets, budget, spatial, experiment, effectiveness=None):
    n = state['n']
    result = {'n_inventories': n, 'n_evaluations': state['decisions']['n'],
              'bmp_count': _stats(state['bmp_count']),
              'total_cost_usd': {'known': state['cost'][0] if state['cost'] else 0,
                                 'unknown': n-(state['cost'][0] if state['cost'] else 0),
                                 'known_cost_statistics': _stats(state['cost'])},
              'stop_reasons': state['stops'], 'metrics': {},
              'decisions': _decision_report(state['decisions'], targets, budget, effectiveness),
              'practices': [{'cps': int(cps), 'placement_count': _stats(e['count']),
                             'inventory_fraction': e['occurrences']/n} for cps, e in state['practices'].items()]}
    for key, e in state['metrics'].items():
        name, loc, quantity = json.loads(key)
        summary = _stats(e['pooled'])
        if 'sample' in e:
            sample = e['sample']
            result.setdefault('distributions', {}).setdefault(name, {}).setdefault(loc, {})[quantity] = distribution(
                sample, method='exact' if len(sample) == summary['n'] else 'uniform_reservoir_v1')
            summary['quantiles'] = {'method': 'exact' if len(sample) == summary['n'] else 'uniform_reservoir_v1',
                                    'sample_size': len(sample),
                                    **{f'p{p:02}': finite(np.quantile(sample, p/100), 'quantile') for p in (5, 50, 95)}}
        if experiment:
            outer = []
            for m in e['outer'].values():
                _add(outer, m[1])
            between_o = outer[2]/outer[0]
            between_i = e['inventory_means'][2]/n
            cells = e['cell_means'][2]/e['cell_means'][0]
            interaction = max(0., cells-between_o-between_i)
            within = e['within_m2']/e['pooled'][0]
            components = {'between_parameter_sets': between_o, 'between_inventories': between_i,
                          'parameter_inventory_interaction': interaction, 'within_combination': within}
            total = e['pooled'][2]/e['pooled'][0]
            summary = {'pooled': summary, 'by_parameter_set': {o: _stats(m) for o,m in e['outer'].items()},
                       'variance': {'population_variance': total, 'components': components,
                                    'fractions': {k: v/total if total > 0 else None for k,v in components.items()}}}
        result['metrics'].setdefault(name, {}).setdefault(loc, {})[quantity] = summary
    if experiment:
        result['decisions_by_parameter_set'] = {o: _decision_report(s, targets, budget, effectiveness) for o,s in state['conditional'].items()}
    if spatial:
        counts = state['spatial']
        def occurrence(*key):
            c = counts.get(_key(*key), 0)
            return {'count': c, 'fraction': c/n}
        parcels = resolved['parcels']
        features = resolved.get('features', [])
        pairs = {(str(p['pid']), cps) for p in parcels+features for cps in p['eligible_cps']}
        result['parcels'] = [{'pid': str(p['pid']), 'host': occurrence('host', str(p['pid'])),
                              'treated': occurrence('treated', str(p['pid']))} for p in parcels]
        result['eligible_pairs'] = [{'pid': pid, 'cps': cps, **occurrence('pair', pid, cps)} for pid,cps in sorted(pairs)]
        if features:
            result['features'] = [{'feature_id': str(f['feature_id']), 'pid': str(f['pid']),
                                   **occurrence('feature', str(f['feature_id']))} for f in features]
            result['feature_pairs'] = [{'feature_id': str(f['feature_id']), 'cps': cps,
                                        **occurrence('feature_pair', str(f['feature_id']), cps)}
                                       for f in features for cps in f['eligible_cps']]
    return result
