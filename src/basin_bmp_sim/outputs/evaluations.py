"""Verify persisted inventory evaluation records without executing a model."""
from dataclasses import asdict
import json

from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.json_io import decode_json
from basin_bmp_sim.common.provenance import read_bytes_with_sha256, read_verified_bytes
from basin_bmp_sim.common.random_streams import (
    evaluation_seed, EVALUATION_SEED_POLICY, experiment_evaluation_seed, EXPERIMENT_SEED_POLICY,
)
from basin_bmp_sim.common.validation import fields, finite, integer
from basin_bmp_sim.config.experiments import parse_experiment
from basin_bmp_sim.contracts.evaluation import parse_metrics, validate_impacts


def recheck_evaluation_files(root, manifest, manifest_digest):
    """Verify an already validated evaluation snapshot again before publication."""
    read_verified_bytes(root / "run_manifest.json", manifest_digest)
    read_verified_bytes(root / "evaluation.yaml", manifest["evaluation_config_sha256"])
    read_verified_bytes(root / "summary.json", manifest["summary_sha256"])
    hashes = manifest["evaluation_sha256"]
    for name, expected in hashes.items():
        read_verified_bytes(root / name, expected)
    if {p.name for p in root.glob("evaluation_*.json")} != set(hashes):
        raise ValueError("Evaluation artifacts changed during analysis")


def load_evaluations(root, inventories, hashes, inventory_digest):
    raw, digest = read_bytes_with_sha256(root / 'run_manifest.json')
    m = decode_json(raw)
    if (not isinstance(m, dict) or m.get('kind') != 'bmp_inventory_evaluation_ensemble' or m.get('status') != 'complete'
            or integer(m.get('schema_version'), 'evaluation schema') != 1
            or m.get('inventory_manifest_sha256') != inventory_digest):
        raise ValueError('Expected a complete evaluation of the specified inventory ensemble')
    cfg = decode_yaml(read_verified_bytes(root / 'evaluation.yaml', m.get('evaluation_config_sha256')))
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
    read_verified_bytes(root / 'summary.json', m.get('summary_sha256'))
    results = []
    for name, (i,o,r) in grid.items():
        row = decode_json(read_verified_bytes(root / name, file_hashes[name]))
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
