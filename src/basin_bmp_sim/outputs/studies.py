"""Publish and verify study manifests against the snapshots in their output directory."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from basin_bmp_sim.common.json_io import decode_json, publish_bytes, publish_json
from basin_bmp_sim.common.paths import confined_child
from basin_bmp_sim.common.provenance import _file_content_sha256


def check_inline_strategies(root: Path, plan: dict) -> None:
    """Verify the generated strategy files against the copies recorded in the plan."""
    for row in plan['strategies']:
        if 'inline_path' in row:
            snapshot = confined_child(root, row['inline_path'])
            if snapshot.read_bytes() != row['inline_strategy'].encode('utf-8'):
                raise ValueError('Inline strategy snapshot differs from study plan')


def study_snapshots_match(root: Path, plan: dict, study_raw: bytes, analysis_raw: bytes) -> bool:
    """Check the three checkpoint snapshots against the current execution plan."""
    return (decode_json(confined_child(root, 'study_plan.json').read_bytes()) == plan
            and confined_child(root, 'study.yaml').read_bytes() == study_raw
            and confined_child(root, 'analysis.yaml').read_bytes() == analysis_raw)


def open_study_checkpoint(
    root: Path, plan: dict, study_raw: bytes, analysis_raw: bytes, *, resume: bool,
) -> None:
    """Publish the plan after all snapshots exist, or verify the saved plan on resume."""
    if resume:
        if not root.is_dir() or not confined_child(root, 'study_plan.json').is_file():
            raise ValueError('No study checkpoint to resume')
        if confined_child(root, 'study_manifest.json').exists():
            load_completed_study(root)
        if not study_snapshots_match(root, plan, study_raw, analysis_raw):
            raise ValueError('Study plan or inputs differ; use a new output directory')
    else:
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise ValueError('Study output directory must be new or empty')
        root.mkdir(parents=True, exist_ok=True)
        publish_bytes(confined_child(root, 'study.yaml'), study_raw)
        publish_bytes(confined_child(root, 'analysis.yaml'), analysis_raw)
        for row in plan['strategies']:
            if 'inline_path' in row:
                path = confined_child(root, row['inline_path'])
                path.parent.mkdir(parents=True, exist_ok=True)
                publish_bytes(path, row['inline_strategy'].encode('utf-8'))
        publish_json(confined_child(root, 'study_plan.json'), plan)
    check_inline_strategies(root, plan)


def strategy_manifest_digests(root: Path, workflow: str, strategy: dict) -> dict[str, str]:
    """Read the completed child manifests for one strategy and hash their exact bytes."""
    directory = strategy['directory']
    if workflow == 'streaming':
        paths = (f'{directory}/run_manifest.json',)
    elif workflow == 'decoupled':
        paths = (f'{directory}/inventories/run_manifest.json', f'{directory}/evaluation/run_manifest.json')
    else:
        raise ValueError(f'Unknown study workflow: {workflow}')
    digests = {}
    for relative in paths:
        raw = confined_child(root, relative).read_bytes()
        child = decode_json(raw)
        if not isinstance(child, dict) or child.get('status') != 'complete':
            raise ValueError(f"Strategy did not complete: {strategy['name']}")
        digests[relative] = sha256(raw).hexdigest()
    return digests


def study_run_digests(root: Path, plan: dict) -> dict[str, str]:
    """Collect child manifest hashes using the paths recorded by the study workflow."""
    runs = {}
    for strategy in plan['strategies']:
        runs.update(strategy_manifest_digests(root, plan['workflow'], strategy))
    return runs


def load_completed_study(study_dir: str | Path) -> tuple[dict, dict]:
    """Read a verified study plan and manifest using only files in the output directory."""
    root = Path(study_dir).resolve(strict=True)
    raw = confined_child(root, 'study_plan.json').read_bytes()
    plan = decode_json(raw)
    manifest_path = confined_child(root, 'study_manifest.json')
    if not manifest_path.is_file():
        raise ValueError('Study has not completed; no study manifest')
    manifest = decode_json(manifest_path.read_bytes())
    if (not isinstance(plan, dict) or not isinstance(manifest, dict)
            or plan.get('kind') != 'bmp_study_plan' or plan.get('schema_version') != 1
            or manifest.get('kind') != 'bmp_study' or manifest.get('schema_version') != 1
            or manifest.get('status') != 'complete' or manifest.get('plan_sha256') != sha256(raw).hexdigest()
            or manifest.get('study_sha256') != _file_content_sha256(confined_child(root, 'study.yaml'))
            or manifest.get('analysis_sha256') != plan['analysis_sha256']
            or manifest['analysis_sha256'] != _file_content_sha256(confined_child(root, 'analysis.yaml'))
            or manifest['runs'] != study_run_digests(root, plan)):
        raise ValueError('Expected verified complete study; study artifacts differ')
    check_inline_strategies(root, plan)
    return plan, manifest


def publish_completed_study(
    root: Path, plan: dict, study_raw: bytes, analysis_raw: bytes, runs: dict[str, str],
) -> Path:
    """Publish the study manifest after rechecking its snapshots and every completed run."""
    check_inline_strategies(root, plan)
    if not study_snapshots_match(root, plan, study_raw, analysis_raw):
        raise ValueError('Study configuration snapshots changed during execution')
    if runs != study_run_digests(root, plan):
        raise ValueError('Strategy manifests changed during study execution')
    destination = confined_child(root, 'study_manifest.json')
    publish_json(destination, {
        'schema_version': 1, 'kind': 'bmp_study', 'status': 'complete',
        'plan_sha256': _file_content_sha256(confined_child(root, 'study_plan.json')),
        'study_sha256': sha256(study_raw).hexdigest(), 'analysis_sha256': sha256(analysis_raw).hexdigest(),
        'runs': runs,
    })
    return destination


def publish_study_report(
    root: Path, out: Path, plan: dict, manifest: dict, report: Path, plot_index: Path,
) -> Path:
    """Bind the analysis and plot index to the completed study used to produce them."""
    if load_completed_study(root) != (plan, manifest):
        raise ValueError('Study changed during reporting')
    destination = out / 'report_manifest.json'
    publish_json(destination, {
        'schema_version': 1, 'kind': 'bmp_study_report', 'status': 'complete',
        'study_manifest_sha256': _file_content_sha256(confined_child(root, 'study_manifest.json')),
        'decision_report_sha256': _file_content_sha256(report), 'plot_index_sha256': _file_content_sha256(plot_index),
    })
    return destination
