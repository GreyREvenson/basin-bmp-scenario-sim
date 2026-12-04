"""Verified reading of immutable completed streaming results."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from basin_bmp_sim.common.json_io import canonical_json, decode_json
from basin_bmp_sim.common.provenance import _file_content_sha256, _require_stable_database, read_verified_bytes


def stream_fingerprint(identity):
    """SHA-256 identity shared by v1 streaming checkpoints and completed manifests."""
    return sha256(canonical_json(identity).encode('ascii')).hexdigest()


def completed_stream_manifest(identity, rng_policy, summary_sha256, database_sha256):
    """Build the v1 manifest from checkpoint metadata and closed output hashes."""
    return {**identity, 'status': 'complete', 'completed_inventories': identity['requested_inventories'],
            'completed_evaluations': identity['requested_evaluations'], 'evaluator_rng_policy': rng_policy,
            'fingerprint': stream_fingerprint(identity), 'summary_sha256': summary_sha256,
            'database_sha256': database_sha256}


def _verified_database(output_dir):
    """Verify the immutable published database and summary before reading."""
    root = Path(output_dir).resolve(strict=True)
    manifest = decode_json((root / 'run_manifest.json').read_bytes())
    path = root / 'stream.sqlite'
    _require_stable_database(path)
    if (manifest.get('kind') != 'bmp_streaming_ensemble' or manifest.get('status') != 'complete'
            or _file_content_sha256(path) != manifest.get('database_sha256')
            or _file_content_sha256(root / 'summary.json') != manifest.get('summary_sha256')):
        raise ValueError('Expected verified complete streaming ensemble')
    return path


def load_streaming_summary(output_dir):
    """Read a completed summary and its verified run identity without retaining rows.

    Compare the published manifest with the transactional checkpoint metadata,
    not just the hashes supplied by the manifest itself. Original input files
    need not still exist; the immutable configuration snapshots are verified.
    """
    root = Path(output_dir).resolve(strict=True)
    raw = (root / 'run_manifest.json').read_bytes()
    manifest = decode_json(raw)
    path = _verified_database(root)
    summary = decode_json(read_verified_bytes(root / 'summary.json', manifest['summary_sha256']))
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        checkpoint = db.execute('SELECT fingerprint,metadata,next_index,status,rng_policy FROM checkpoint WHERE id=1').fetchone()
    if checkpoint is None:
        raise ValueError('Missing streaming checkpoint')
    fingerprint, metadata, count, status, policy = checkpoint
    identity = decode_json(metadata)
    expected = completed_stream_manifest(
        identity, decode_json(policy), manifest['summary_sha256'], manifest['database_sha256'],
    )
    if (status != 'complete' or fingerprint != expected['fingerprint']
            or canonical_json(manifest) != canonical_json(expected)
            or count != identity['requested_inventories']
            or summary.get('kind') != 'bmp_streaming_summary'
            or summary.get('schema_version') != 1
            or summary.get('metrics_schema') != identity['metrics']
            or summary.get('n_inventories') != count
            or summary.get('n_evaluations') != identity['requested_evaluations']):
        raise ValueError('Streaming manifest, summary and checkpoint identity differ')
    copies = identity['configuration_sha256']
    if set(copies) != {'strategy.yaml', 'evaluation.yaml', 'resolved_strategy.yaml'} or any(
            _file_content_sha256(root / name) != digest for name, digest in copies.items()):
        raise ValueError('Streaming configuration snapshot differs')
    _verified_database(root)
    if (root / 'run_manifest.json').read_bytes() != raw:
        raise ValueError('Streaming manifest changed during analysis')
    return manifest, summary, sha256(raw).hexdigest()


def iter_retained_evaluations(output_dir):
    """Read retained scalar records, possibly a user-selected metric or inventory subset."""
    with closing(sqlite3.connect(_verified_database(output_dir).as_uri()+'?mode=ro', uri=True)) as db:
        for (payload,) in db.execute('SELECT payload FROM evaluations ORDER BY inventory_id,parameter_set_id,replicate_id'):
            yield decode_json(payload)


def iter_retained_inventories(output_dir):
    """Read retained physical inventories without loading the entire ensemble."""
    with closing(sqlite3.connect(_verified_database(output_dir).as_uri()+'?mode=ro', uri=True)) as db:
        for (payload,) in db.execute('SELECT payload FROM inventories ORDER BY inventory_id'):
            yield decode_json(payload)
