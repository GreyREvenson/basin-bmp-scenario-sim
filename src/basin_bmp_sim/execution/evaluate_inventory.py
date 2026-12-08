"""Evaluate a completed BMP inventory ensemble with a user-selected model."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys

import yaml

from basin_bmp_sim.analysis import attributed_trajectories
from basin_bmp_sim.analysis.evaluation_summaries import summarize_evaluations
from basin_bmp_sim.analysis.experiment_analysis import summarize_experiment, summarize_targets
from basin_bmp_sim.common.io import decode_yaml
from basin_bmp_sim.common.paths import validate_output_paths
from basin_bmp_sim.common.provenance import (
    _file_content_sha256, external_factory_source, scientific_software_manifest, snapshot_assets,
    sqlite_companions,
)
from basin_bmp_sim.common.random_streams import experiment_evaluation_seed
from basin_bmp_sim.config.evaluation import evaluation_input_paths, parse_evaluation
from basin_bmp_sim.contracts.evaluation import evaluator_rng_policy
from basin_bmp_sim.execution.evaluation import evaluate_inventory, load_evaluator_factory, open_evaluator
from basin_bmp_sim.execution.experiments import draw_parameter_set
from basin_bmp_sim.outputs.evaluations import EvaluationWriter
from basin_bmp_sim.outputs.inventories import inventory_source, read_inventory


def evaluate_ensemble(config_path: str | Path, inventory_dir: str | Path, output_dir: str | Path) -> Path:
    """Run a trusted evaluator factory per parameter set, then evaluate in ID order.

    The factory receives (parameters, input_files) and returns a callable
    (inventory, rng). The bundled formulation discovers its file dependencies; external plugins
    must explicitly declare their scientific dependencies.

    Parameters
    ----------
    config_path : str or pathlib.Path
        Path to the workflow YAML configuration.
    inventory_dir : str or pathlib.Path
        Directory containing a completed physical inventory ensemble.
    output_dir : str or pathlib.Path
        Destination directory for workflow outputs.

    Returns
    -------
    pathlib.Path
        Completed evaluation manifest after the full selected experiment grid,
        evaluator cleanup and input provenance checks succeed.
    """
    source = Path(config_path).resolve(strict=True)
    raw = source.read_bytes()
    config = decode_yaml(raw)
    plan = parse_evaluation(config)
    seed, metrics, factory_name = plan.base_seed, plan.metrics, plan.factory
    parameters, experiment = plan.parameters, plan.experiment
    targets, trajectory_config = plan.targets, plan.trajectory
    trajectory_state = {}
    assets = evaluation_input_paths(config, source.parent)
    root, out = Path(inventory_dir).resolve(strict=True), Path(output_dir).resolve()
    # Check the output before loading any executable user model.
    protected = [source, root, Path(__file__).resolve().parents[1], *assets.values(),
                 *(p for path in assets.values() for p in sqlite_companions(path))]
    validate_output_paths([out], protected)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError("Evaluation output directory must be new or empty")
    n, hashes, inventory_manifest_hash = inventory_source(root)
    ids = experiment.inventory_ids if experiment and experiment.inventory_ids is not None else tuple(range(1, n + 1))
    if max(ids) > n:
        raise ValueError("Requested inventory_id does not exist in inventory ensemble")
    parameter_sets = experiment.parameter_sets if experiment else 1
    replicates = experiment.replicates if experiment else 1
    # Draw and validate all configured outer parameters before reserving output.
    draws = {o: draw_parameter_set(experiment, seed, o) if experiment else {}
             for o in range(1, parameter_sets + 1)}
    asset_snapshot = snapshot_assets(assets)
    if evaluation_input_paths(config, source.parent) != assets:
        raise ValueError("Scientific input references changed during preparation")
    factory_source = external_factory_source(factory_name)
    validate_output_paths([out], [factory_source, *(Path(f["path"]) for rows in asset_snapshot.values() for f in rows)])
    software = scientific_software_manifest(factory_name)
    writer = EvaluationWriter(
        out, raw, plan, ids, inventory_dir=root, inventory_manifest_hash=inventory_manifest_hash,
        parameter_draws=draws, asset_snapshot=asset_snapshot, software=software,
    )
    factory = load_evaluator_factory(factory_name)
    results = []
    rng_policy = None
    for o in range(1, parameter_sets + 1):
        with open_evaluator(factory, {**parameters, **draws[o]}, assets, metrics,
                            attributed_impacts=trajectory_config is not None) as evaluator:
            policy = evaluator_rng_policy(evaluator)
            if o == 1:
                rng_policy = policy
            elif policy != rng_policy:
                raise ValueError("Evaluator RNG policy changed across parameter sets")
            for i in ids:
                inventory, inventory_hash = read_inventory(root, i, hashes)
                for r in range(1, replicates + 1):
                    result = evaluate_inventory(
                        inventory, evaluator, metrics, seed,
                        seed_override=experiment_evaluation_seed(seed, o, i, r) if experiment else None,
                        attributed_impacts=trajectory_config is not None,
                    )
                    if experiment:
                        result.update(parameter_set_id=o, replicate_id=r)
                    attributed_trajectories.update(trajectory_state, trajectory_config, inventory, result, targets)
                    result["inventory_sha256"] = inventory_hash
                    writer.write_result(result)
                    results.append(result)
    if experiment:
        summary = summarize_experiment(results, metrics, ids, parameter_sets, replicates, targets)
    else:
        summary = summarize_evaluations(results, metrics)
        if targets:
            summary["targets"] = summarize_targets(results, targets)
    if trajectory_config is not None:
        summary["trajectories"] = attributed_trajectories.report(trajectory_state, trajectory_config, targets)
    summary_hash = writer.write_summary(summary)
    if (inventory_source(root) != (n, hashes, inventory_manifest_hash)
            or _file_content_sha256(source) != sha256(raw).hexdigest()
            or evaluation_input_paths(config, source.parent) != assets
            or snapshot_assets(assets) != asset_snapshot
            or scientific_software_manifest(factory_name) != software):
        raise ValueError("Evaluation inputs or software changed during execution")
    return writer.complete(summary_hash, rng_policy)


def main(argv=None):
    """Evaluate a completed physical inventory ensemble from CLI configuration.

    Parameters
    ----------
    argv : sequence of str or None, optional
        Command-line arguments; None uses the process command line.

    Returns
    -------
    int
        Zero on success; validation or execution failures terminate through
        argparse.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configuration", help="Evaluation YAML (trusted Python factory)")
    parser.add_argument("inventory_dir", help="Complete standalone inventory directory")
    parser.add_argument("output_dir", help="New or empty output directory")
    args = parser.parse_args(argv)
    try:
        manifest = evaluate_ensemble(args.configuration, args.inventory_dir, args.output_dir)
    except (OSError, ValueError, ImportError, yaml.YAMLError) as exc:
        parser.exit(2, f"Error: {exc}\n")
    print(manifest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
