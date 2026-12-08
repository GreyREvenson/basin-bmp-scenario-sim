"""Model-independent implementation frequencies and decision statistics."""
from collections import Counter, defaultdict

from basin_bmp_sim.analysis.evaluation_summaries import statistics, summarize_inventory_attributes
from basin_bmp_sim.analysis.objectives import metric_value, signed_benefit, target_attained
from basin_bmp_sim.common.validation import finite
from basin_bmp_sim.domain.inventory import validate_inventory


def implementation_summary(inventories, parcels, practices, features=()):
    """Count each physical inventory once, including zero-implementation parcels.

    Treatment frequency means any positive treatment fraction, not a physical
    union of footprints or a scientific estimate of environmental benefit.

    Parameters
    ----------
    inventories : sequence of dict
        Distinct physical inventory records; scientific replicates must not
        duplicate the physical population.
    parcels : sequence of dict
        Complete physical parcel domain with pid and eligible_cps fields.
    practices : sequence of dict
        Configured practice codes, eligibility metadata and physical design
        definitions.
    features : sequence of dict
        Optional implementation features with stable IDs, host parcel IDs
        and eligible practices.

    Returns
    -------
    dict
        Physical counts, cost summaries and parcel/practice/feature
        occurrence frequencies.
    """
    n = len(inventories)
    if not n or len({i['realization_id'] for i in inventories}) != n:
        raise ValueError('Expected nonempty unique inventories')
    eligible = {str(p['pid']): set(p['eligible_cps']) for p in parcels}
    codes = sorted(p['cps'] for p in practices)
    feature_map = {str(f['feature_id']): (str(f['pid']), set(f['eligible_cps'])) for f in features}
    feature_counts, feature_pairs = Counter(), Counter()
    all_pairs = {(pid, cps) for pid, eligible_codes in eligible.items() for cps in eligible_codes}
    all_pairs.update((pid, cps) for pid, eligible_codes in feature_map.values() for cps in eligible_codes)
    hosts, treated, pairs, practice_counts, stops = Counter(), Counter(), Counter(), defaultdict(list), Counter()
    for inv in inventories:
        validate_inventory(inv)
        inv_hosts, inv_treated, counts = set(), set(), Counter()
        inv_pairs, inv_features, inv_feature_pairs = set(), set(), set()
        for p in inv['placements']:
            pid, cps = p['pid'], p['cps']
            fid = p.get('feature_id')
            allowed = (pid in eligible and cps in eligible[pid]) if fid is None else (
                fid in feature_map and feature_map[fid][0] == pid and cps in feature_map[fid][1])
            if not allowed or cps not in codes:
                raise ValueError('Placement outside declared parcel/practice eligibility')
            inv_pairs.add((pid, cps))
            if fid is not None:
                inv_features.add(fid)
                inv_feature_pairs.add((fid, cps))
            inv_hosts.add(pid)
            counts[cps] += 1
            for t in p['design']['treated']:
                if t['pid'] not in eligible:
                    raise ValueError('Treatment outside declared parcel domain')
                if t['fraction'] > 0:
                    inv_treated.add(t['pid'])
        pairs.update(inv_pairs)
        feature_counts.update(inv_features)
        feature_pairs.update(inv_feature_pairs)
        hosts.update(inv_hosts)
        treated.update(inv_treated)
        stops[inv['stop_reason']] += 1
        for cps in codes:
            practice_counts[cps].append(counts[cps])
    return {'n_inventories': n, **summarize_inventory_attributes(inventories),
            'stop_reasons': dict(stops),
            'parcels': [{'pid': pid, 'host_count': hosts[pid], 'host_fraction': hosts[pid]/n,
                         'treated_count': treated[pid], 'treated_fraction_of_inventories': treated[pid]/n}
                        for pid in sorted(eligible)],
            'eligible_pairs': [{'pid': pid, 'cps': cps, 'count': pairs[pid, cps], 'fraction': pairs[pid, cps]/n}
                               for pid, cps in sorted(all_pairs)],
            **({'features': [{'feature_id': fid, 'pid': feature_map[fid][0], 'count': feature_counts[fid],
                             'fraction': feature_counts[fid]/n} for fid in sorted(feature_map)],
                'feature_pairs': [{'feature_id': fid, 'cps': cps, 'count': feature_pairs[fid, cps],
                                   'fraction': feature_pairs[fid, cps]/n}
                                  for fid in sorted(feature_map) for cps in sorted(feature_map[fid][1])]}
               if feature_map else {}),
            'practices': [{'cps': cps, 'placement_count': statistics(practice_counts[cps]),
                           'inventory_fraction': sum(v > 0 for v in practice_counts[cps])/n} for cps in codes]}


def decision_summary(results, targets, budget=None, effectiveness=None):
    """Empirical outcome and cost statistics for a complete balanced grid.

    Unknown cost is never zero. Joint attainment has lower/upper bounds when
    a successful environmental outcome has unknown budget status.

    Parameters
    ----------
    results : sequence of dict
        Verified scientific evaluation records with inventory identities and
        declared metric values.
    targets : sequence of dict
        Validated named environmental thresholds with metric, location,
        quantity and inclusive comparison operator.
    budget : float or None
        Whole-inventory affordability threshold in USD; None disables the
        budget comparison.
    effectiveness : dict or None
        Paired-change selector and favorable direction for cost per
        beneficial unit; None disables this calculation.

    Returns
    -------
    dict
        Environmental attainment, affordability bounds and optional cost-
        effectiveness statistics.
    """
    if not results:
        raise ValueError('Expected nonempty evaluation results')
    n = len(results)
    cost = [r['total_cost_usd'] for r in results]
    def fraction_bounds(states):
        """Count confirmed and unresolved outcomes and their empirical bounds.

        Parameters
        ----------
        states : list of bool or None
            Attainment decisions, with None marking unresolved status.

        Returns
        -------
        dict
            Counts and empirical fractions for the recorded population.
        """
        yes, unknown = states.count(True), states.count(None)
        return {'n': len(states), 'attained': yes, 'unknown': unknown,
                'fraction_lower': yes/len(states), 'fraction_upper': (yes+unknown)/len(states)}
    within = [None if c is None else c <= budget for c in cost] if budget is not None else None
    hits = {t['name']: [target_attained(metric_value(row, t), t) for row in results] for t in targets}
    report = {'n_evaluations': n, 'targets': {name: fraction_bounds(vals) for name, vals in hits.items()}}
    if hits:
        hits_all = [all(vals) for vals in zip(*hits.values())]
        report['all_targets'] = fraction_bounds(hits_all)
    if within is not None:
        report['budget_usd'] = budget
        report['within_budget'] = fraction_bounds(within)
        report['joint_budget_targets'] = {name: fraction_bounds([w if hit else False for w, hit in zip(within, vals)])
                                          for name, vals in hits.items()}
        if hits:
            report['joint_budget_all_targets'] = fraction_bounds([w if hit else False for w, hit in zip(within, hits_all)])
    if effectiveness is not None:
        benefit = [signed_benefit(metric_value(row, effectiveness), effectiveness) for row in results]
        ratios = [finite(c/b, 'cost per beneficial unit') for c, b in zip(cost, benefit) if c is not None and b > 0]
        report['cost_effectiveness'] = {'definition': effectiveness, 'positive_benefit': sum(b > 0 for b in benefit),
                                        'nonpositive_benefit': sum(b <= 0 for b in benefit),
                                        'unknown_cost_positive_benefit': sum(c is None and b > 0 for c,b in zip(cost, benefit)),
                                        'cost_per_beneficial_unit': statistics(ratios) if ratios else None}
    return report
