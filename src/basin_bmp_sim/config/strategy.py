"""Resolve explicitly declared physical strategy assets without native science."""
from copy import deepcopy
import logging
from pathlib import Path

from basin_bmp_sim.common.distributions import stats_from_row
from basin_bmp_sim.common.units import canonical_cost_unit
from basin_bmp_sim.common.validation import integer, list_value, text
from basin_bmp_sim.bmp_generation.cost_tables import load_cost_table
from basin_bmp_sim.common.logging import log_scope  # installs Logger.verbose
from basin_bmp_sim.config.parcel_source import parcel_source_path, domain_source_path, resolve_parcel_source


def cost_source_path(config, base):
    if 'cost_table' not in config:
        return None
    path = (base / text(config['cost_table'], 'cost_table')).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() != '.csv':
        raise ValueError('cost_table must be a CSV file')
    return path


def strategy_sources(config, base):
    return [p for p in (parcel_source_path(config, base), domain_source_path(config, base),
                        cost_source_path(config, base)) if p is not None]


def absolute_strategy_paths(config, base):
    """Make an inline strategy relocatable into a study-owned snapshot."""
    result = deepcopy(config)
    package = parcel_source_path(result, base)
    domain = domain_source_path(result, base)
    costs = cost_source_path(result, base)
    if package is not None:
        result['parcel_source']['path'] = str(package)
    if domain is not None:
        result['parcel_source']['domain_path'] = str(domain)
    if costs is not None:
        result['cost_table'] = str(costs)
    return result


def resolve_strategy(config, base):
    """Resolve spatial and economic data into the ordinary physical contract."""
    result = deepcopy(config)
    costs = cost_source_path(result, base)
    if costs is not None:
        rows = list_value(result['practices'], 'practices', nonempty=True)
        if any('cost_components' in row for row in rows):
            raise ValueError('Use cost_table or inline cost_components, not both')
        codes = [integer(row['cps'], 'cps', 1) for row in rows]
        table = load_cost_table(costs, codes, logging.getLogger(__name__))
        for row in rows:
            components = []
            if table is not None:
                for _, component in table[table.cps == row['cps']].iterrows():
                    unit, _ = canonical_cost_unit(component['unit'])
                    components.append({'unit': unit, 'statistics': stats_from_row(component)})
            if components:
                row['cost_components'] = components
        del result['cost_table']
    return resolve_parcel_source(result, base)
