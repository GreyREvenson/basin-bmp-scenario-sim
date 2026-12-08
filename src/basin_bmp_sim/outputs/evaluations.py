"""Write and verify materialized inventory evaluation ensembles."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json

from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.json_io import decode_json, replace_reserved_json, write_json
from basin_bmp_sim.common.provenance import _file_content_sha256, read_bytes_with_sha256, read_verified_bytes
from basin_bmp_sim.common.random_streams import (
    evaluation_seed, EVALUATION_SEED_POLICY, experiment_evaluation_seed, EXPERIMENT_SEED_POLICY,
)
from basin_bmp_sim.common.validation import fields, finite, integer
from basin_bmp_sim.config.experiments import parse_experiment
from basin_bmp_sim.contracts.evaluation import EVALUATION_SCHEMA_VERSION, parse_metrics, validate_impacts
from basin_bmp_sim.outputs.inventories import inventory_filename


def _evaluation_filename(inventory_id, parameter_set_id=None, replicate_id=None):
    """Construct the canonical filename for one scientific evaluation.

    Parameters
    ----------
    inventory_id : int
        Positive one-based physical inventory identifier.
    parameter_set_id : int or None, optional
        Outer parameter-set ID, or None for the single-evaluation legacy layout.
    replicate_id : int or None, optional
        Replicate ID paired with the parameter-set ID, or None for the legacy
        layout.

    Returns
    -------
    str
        Inventory filename optionally suffixed by outer parameter-set and
        replicate IDs.
    """
    if parameter_set_id is None:
        return f"evaluation_{inventory_id}.json"
    return f"evaluation_{inventory_id}_{parameter_set_id}_{replicate_id}.json"


class EvaluationWriter:
    """Keep the run incomplete until its snapshots, result files and summary are verified."""

    def __init__(self, root, config_bytes, plan, inventory_ids, *, inventory_dir,
                 inventory_manifest_hash, parameter_draws, asset_snapshot, software):
        """Reserve an incomplete evaluation output and snapshot its configuration.

        Parameters
        ----------
        root : pathlib.Path
            Resolved directory containing the run artifacts.
        config_bytes : bytes
            Exact submitted evaluation YAML bytes retained in the output.
        plan : EvaluationPlan
            Validated metrics, scientific experiment, seed and requested capability
            declarations.
        inventory_ids : sequence of int
            Ordered physical inventory IDs defining the selected experiment grid.
        inventory_dir : str or pathlib.Path
            Directory containing a completed physical inventory ensemble.
        inventory_manifest_hash : str
            SHA-256 digest of the exact source inventory manifest.
        parameter_draws : mapping of int to dict
            Realized outer parameter values keyed by parameter-set ID.
        asset_snapshot : dict
            Recorded file paths and digests for all declared scientific assets.
        software : dict
            Recorded framework source hashes and runtime dependency versions.
        """
        self.root = root
        self._hashes = {}
        experiment = plan.experiment
        self._manifest = {
            "schema_version": EVALUATION_SCHEMA_VERSION, "kind": "bmp_inventory_evaluation_ensemble",
            "status": "incomplete", "requested_realizations": len(inventory_ids),
            "inventory_dir": str(inventory_dir), "inventory_manifest_sha256": inventory_manifest_hash,
            "evaluation_config_sha256": sha256(config_bytes).hexdigest(), "evaluation_base_seed": plan.base_seed,
            "seed_policy": EVALUATION_SEED_POLICY, "factory": plan.factory,
            "metrics": [asdict(m) for m in plan.metrics], "input_files": asset_snapshot, "software": software,
        }
        if experiment:
            self._manifest.update(
                experiment={"design": asdict(experiment), "inventory_ids": list(inventory_ids),
                            "sampled_parameters": {str(o): v for o, v in parameter_draws.items()}},
                seed_policy=EXPERIMENT_SEED_POLICY,
                requested_evaluations=len(inventory_ids) * experiment.parameter_sets * experiment.replicates,
            )
        if plan.targets:
            self._manifest["targets"] = plan.targets
        root.mkdir(parents=True, exist_ok=True)
        write_json(root / "run_manifest.json", self._manifest)
        with (root / "evaluation.yaml").open("xb") as stream:
            stream.write(config_bytes)

    def write_result(self, result):
        """Write one immutable result and register its content hash.

        Parameters
        ----------
        result : dict
            Validated evaluation result with physical identity and declared metric
            values.
        """
        name = _evaluation_filename(result["realization_id"], result.get("parameter_set_id"), result.get("replicate_id"))
        path = self.root / name
        write_json(path, result)
        self._hashes[name] = _file_content_sha256(path)

    def write_summary(self, summary):
        """Write the ensemble summary before publishing completion.

        Parameters
        ----------
        summary : dict
            Computed ensemble summary to serialize or validate.

        Returns
        -------
        str
            SHA-256 digest of the exact serialized summary bytes.
        """
        path = self.root / "summary.json"
        write_json(path, {**summary, "metrics_schema": self._manifest["metrics"]})
        return _file_content_sha256(path)

    def complete(self, summary_hash, rng_policy) -> Path:
        """Validate result coverage and publish the completed evaluation manifest.

        Parameters
        ----------
        summary_hash : str
            SHA-256 digest of the serialized ensemble summary.
        rng_policy : str or None
            Evaluator-declared random-stream policy, or None when no policy is
            declared.

        Returns
        -------
        pathlib.Path
            Completed evaluation manifest after verifying all recorded artifact
            hashes.
        """
        manifest = self._manifest
        requested = manifest["requested_realizations"]
        if (len(self._hashes) != manifest.get("requested_evaluations", requested)
                or _file_content_sha256(self.root / "evaluation.yaml") != manifest["evaluation_config_sha256"]
                or {p.name for p in self.root.glob("evaluation_*.json")} != set(self._hashes)
                or any(_file_content_sha256(self.root / name) != digest for name, digest in self._hashes.items())
                or _file_content_sha256(self.root / "summary.json") != summary_hash):
            raise ValueError("Exported evaluation files changed during execution")
        if rng_policy is not None:
            manifest["evaluator_rng_policy"] = rng_policy
        if "experiment" in manifest:
            manifest["completed_evaluations"] = len(self._hashes)
        manifest.update(status="complete", completed_realizations=requested,
                        evaluation_sha256=self._hashes, summary_sha256=summary_hash)
        path = self.root / "run_manifest.json"
        replace_reserved_json(path, manifest)
        return path


def read_evaluation_summary(root: Path, manifest: dict) -> dict:
    """Load an ensemble summary whose bytes match the completed manifest.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    manifest : dict
        Completed run manifest containing identities and artifact hashes.

    Returns
    -------
    dict
        Decoded summary after verifying its content digest.
    """
    return decode_json(read_verified_bytes(root / "summary.json", manifest["summary_sha256"]))


def recheck_evaluation_files(root, manifest, manifest_digest):
    """Reject source or result artifacts changed since initial verification.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    manifest : dict
        Completed run manifest containing identities and artifact hashes.
    manifest_digest : str
        SHA-256 digest of the exact manifest bytes originally verified.
    """
    read_verified_bytes(root / "run_manifest.json", manifest_digest)
    read_verified_bytes(root / "evaluation.yaml", manifest["evaluation_config_sha256"])
    read_verified_bytes(root / "summary.json", manifest["summary_sha256"])
    hashes = manifest["evaluation_sha256"]
    for name, expected in hashes.items():
        read_verified_bytes(root / name, expected)
    if {p.name for p in root.glob("evaluation_*.json")} != set(hashes):
        raise ValueError("Evaluation artifacts changed during analysis")


def load_evaluations(root, inventories, hashes, inventory_digest):
    """Validate and load the complete crossed grid of immutable evaluation records.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    inventories : mapping of int to dict
        Validated physical inventory records keyed by their realization IDs.
    hashes : mapping of str to str
        Expected artifact SHA-256 digests keyed by filename.
    inventory_digest : str
        SHA-256 digest of the source physical-inventory manifest.

    Returns
    -------
    tuple
        Evaluation records, declared metrics, manifest digest and validated
        manifest covering the complete selected experiment grid.
    """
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
    grid = {(_evaluation_filename(i, o, r) if exp else _evaluation_filename(i)): (i,o,r)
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
                or row['inventory_sha256'] != hashes[inventory_filename(i)]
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
