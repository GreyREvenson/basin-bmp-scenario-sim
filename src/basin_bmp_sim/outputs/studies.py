"""Publish and verify study manifests against the snapshots in their output directory."""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path

from basin_bmp_sim.common.json_io import decode_json, publish_bytes, publish_json
from basin_bmp_sim.common.paths import confined_child
from basin_bmp_sim.common.provenance import _file_content_sha256


def check_inline_strategies(root: Path, plan: dict) -> None:
    """Verify that each retained inline strategy matches its prepared source.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.
    """
    for row in plan['strategies']:
        if 'inline_path' in row:
            snapshot = confined_child(root, row['inline_path'])
            if snapshot.read_bytes() != row['inline_strategy'].encode('utf-8'):
                raise ValueError('Inline strategy snapshot differs from study plan')


def study_snapshots_match(root: Path, plan: dict, study_raw: bytes, analysis_raw: bytes) -> bool:
    """Compare persisted study configuration snapshots with the prepared plan.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.
    study_raw : bytes
        Exact source study YAML bytes retained in the checkpoint.
    analysis_raw : bytes
        Generated analysis YAML bytes retained in the checkpoint.

    Returns
    -------
    bool
        True when study YAML, analysis YAML and prepared plan snapshots are
        unchanged. Inline strategy files are checked separately.
    """
    return (decode_json(confined_child(root, 'study_plan.json').read_bytes()) == plan
            and confined_child(root, 'study.yaml').read_bytes() == study_raw
            and confined_child(root, 'analysis.yaml').read_bytes() == analysis_raw)


def open_study_checkpoint(
    root: Path, plan: dict, study_raw: bytes, analysis_raw: bytes, *, resume: bool,
) -> None:
    """Create or verify an incomplete study checkpoint and its source snapshots.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.
    study_raw : bytes
        Exact source study YAML bytes retained in the checkpoint.
    analysis_raw : bytes
        Generated analysis YAML bytes retained in the checkpoint.
    resume : bool
        Whether to reopen and verify an existing checkpoint instead of reserving
        a fresh run.
    """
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
    """Read the completed child manifests for one strategy and hash their exact bytes.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    workflow : str
        Study execution mode, either decoupled or streaming.
    strategy : dict
        Prepared strategy entry containing its name and relative output
        directory.

    Returns
    -------
    dict of str to str
        Paths relative to the study root mapped to completed child manifest
        digests.
    """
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
    """Collect every completed child run manifest referenced by the study plan.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.

    Returns
    -------
    dict of str to str
        Expected study-relative child manifest paths and their content digests.
    """
    runs = {}
    for strategy in plan['strategies']:
        runs.update(strategy_manifest_digests(root, plan['workflow'], strategy))
    return runs


def load_completed_study(study_dir: str | Path) -> tuple[dict, dict]:
    """Read a verified study plan and manifest using only files in the output directory.

    Parameters
    ----------
    study_dir : str or pathlib.Path
        Directory containing the completed study checkpoint and child runs.

    Returns
    -------
    tuple of dict and dict
        Verified prepared study plan and completed manifest, including unchanged
        child-manifest references.
    """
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
    """Publish study completion after rechecking all snapshots and child manifests.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.
    study_raw : bytes
        Exact source study YAML bytes retained in the checkpoint.
    analysis_raw : bytes
        Generated analysis YAML bytes retained in the checkpoint.
    runs : dict
        Completed child manifests and their verified SHA-256 digests.

    Returns
    -------
    pathlib.Path
        Completed study manifest recording the verified child run digests.
    """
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
    """Bind the analysis and plot index to the completed study used to produce them.

    Parameters
    ----------
    root : pathlib.Path
        Resolved directory containing the run artifacts.
    out : pathlib.Path
        Resolved destination directory for the published artifacts.
    plan : dict
        Prepared study plan defining strategies, execution and reporting
        configuration.
    manifest : dict
        Completed run manifest containing identities and artifact hashes.
    report : pathlib.Path
        Published decision-report JSON whose exact bytes are included in the
        report manifest.
    plot_index : pathlib.Path
        Published figure index whose exact bytes are included in the report
        manifest.

    Returns
    -------
    pathlib.Path
        Report manifest binding the analysis output and plot index to the
        completed study.
    """
    if load_completed_study(root) != (plan, manifest):
        raise ValueError('Study changed during reporting')
    destination = out / 'report_manifest.json'
    publish_json(destination, {
        'schema_version': 1, 'kind': 'bmp_study_report', 'status': 'complete',
        'study_manifest_sha256': _file_content_sha256(confined_child(root, 'study_manifest.json')),
        'decision_report_sha256': _file_content_sha256(report), 'plot_index_sha256': _file_content_sha256(plot_index),
    })
    return destination
