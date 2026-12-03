"""Validate metric objectives shared by studies and analysis commands."""
from basin_bmp_sim.common.validation import fields
from basin_bmp_sim.analysis.uncertainty_experiment import parse_targets

def validate_objective(spec, metrics, *, effectiveness=False):
    fields(spec, {'metric','location','quantity','direction'}, set(), 'objective')
    direction = spec['direction']
    if direction not in ('increase','decrease'):
        raise ValueError('Objective direction must be increase or decrease')
    parse_targets([dict(name='objective', metric=spec['metric'], location=spec['location'], quantity=spec['quantity'],
                        operator='>=', threshold=0)], metrics)
    if effectiveness and spec['quantity'] != 'change':
        raise ValueError('Cost effectiveness requires paired change')
    return spec
