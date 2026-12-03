"""Generate, evaluate and summarize independent BMP inventories in bounded batches."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, wait as wait_for_futures
from contextlib import closing, contextmanager, ExitStack
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import multiprocessing
from multiprocessing.connection import wait
import os
from pathlib import Path
import re
import sqlite3
import sys

import yaml

from basin_bmp_sim.analysis import streaming_summary
from basin_bmp_sim.analysis.uncertainty_experiment import parse_targets
from basin_bmp_sim.common.io import _UniqueConfigLoader
from basin_bmp_sim.common.json_io import decode_json
from basin_bmp_sim.common.paths import replace_with_windows_retry, validate_output_paths
from basin_bmp_sim.common.validation import fields, finite, integer, text
from basin_bmp_sim.analysis import trajectories
from basin_bmp_sim.execution.evaluate_inventory import _snapshot_assets
from basin_bmp_sim.execution.analyze_inventory import _objective
from basin_bmp_sim.execution.generate_inventory import _source_hash
from basin_bmp_sim.execution.input_provenance import (
    _file_content_sha256, _require_stable_database, external_factory_source, scientific_software_manifest, sqlite_companions, evaluation_input_paths,
)
from basin_bmp_sim.contracts.evaluation import EVALUATION_SCHEMA_VERSION, parse_metrics
from basin_bmp_sim.execution.evaluation import (
    EVALUATION_SEED_POLICY, evaluate_inventory, load_evaluator_factory, open_evaluator,
)
from basin_bmp_sim.interfaces.uncertainty import (
    EXPERIMENT_SEED_POLICY, draw_parameter_set, experiment_evaluation_seed, parse_experiment,
)
from basin_bmp_sim.implementation.strategy_inputs import absolute_strategy_paths, strategy_sources, resolve_strategy
from basin_bmp_sim.implementation.strategy import ImplementationStrategy, SEED_POLICY


def _json(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


def _hash(value):
    return sha256(_json(value).encode('ascii')).hexdigest()


class _Worker:
    """Each process owns its prepared strategy and evaluator per parameter set."""
    def __init__(self, resolved, config, assets):
        self.strategy = ImplementationStrategy(resolved)
        self.metrics = parse_metrics(config['metrics'])
        self.seed = config['evaluation_base_seed']
        self.attributed_impacts = config.get('trajectory') is not None
        parameters = config.get('parameters', {})
        self.experiment = parse_experiment(config['experiment'], parameters) if 'experiment' in config else None
        factory = load_evaluator_factory(config['factory'])
        self.models = []
        with ExitStack() as preparation:
            for o in range(1, (self.experiment.parameter_sets if self.experiment else 1) + 1):
                draws = draw_parameter_set(self.experiment, self.seed, o) if self.experiment else {}
                self.models.append(preparation.enter_context(open_evaluator(
                    factory, {**parameters, **draws}, assets, self.metrics,
                    attributed_impacts=self.attributed_impacts,
                )))
            policies = [getattr(m, 'rng_policy', None) for m in self.models]
            if any(p != policies[0] for p in policies):
                raise ValueError('Inconsistent evaluator RNG policy')
            self.policy = policies[0]
            self._resources = preparation.pop_all()

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return self._resources.__exit__(*exc_info)

    def evaluate(self, i):
        inventory = self.strategy.generate(i, self.strategy.worker_seed(i))
        # Hash the same serialized inventory bytes as the decoupled writer.
        digest = sha256((json.dumps(inventory, indent=2, allow_nan=False) + "\n")
                        .replace("\n", os.linesep).encode("utf-8")).hexdigest()
        rows = []
        for o, model in enumerate(self.models, 1):
            for r in range(1, (self.experiment.replicates if self.experiment else 1)+1):
                kwargs = {'seed_override': experiment_evaluation_seed(self.seed, o, i, r)} if self.experiment else {}
                row = evaluate_inventory(inventory, model, self.metrics, self.seed,
                                         attributed_impacts=self.attributed_impacts, **kwargs)
                if self.experiment:
                    row.update(parameter_set_id=o, replicate_id=r)
                row['inventory_sha256'] = digest
                rows.append(row)
        return inventory, rows, self.policy


_session_connections = ()


class _SessionDisconnected(RuntimeError):
    """Defer transport failure diagnosis until other sessions can stop/drain."""

    def __init__(self, session_index):
        super().__init__('Evaluation worker connection closed before shutdown')
        self.session_index = session_index


def _initialize_sessions(connections):
    """Transfer pipe handles during spawn, without a runtime resource server."""
    global _session_connections
    _session_connections = connections


def _sessions_started():
    """Wake the executor manager after all process sentinels are registered.

    Submitting a task wakes the manager before a new process is spawned. Our
    long-lived sessions exchange data outside the task queue, so a final queued
    no-op ensures that the manager observes the complete set of processes even
    if the last process dies before it can send its first acknowledgement.
    """


def _run_worker_session(index, args):
    """Own prepared evaluators for a whole spawned session, not one inventory.

    A session returns only after its evaluator contexts have closed. Its future
    therefore carries evaluation/preparation/cleanup failures to the parent.
    Pipes send completed values directly, without a queue feeder to outlive the
    session or an exit hook whose exceptions the parent cannot observe.
    """
    connection = _session_connections[index]
    # No other process may keep this session's peer open after startup; EOF
    # must remain observable if a worker exits during a result transfer.
    for position, other in enumerate(_session_connections):
        if position != index:
            other.close()
    with closing(connection):
        connection.send('ready')
        with _Worker(*args) as worker:
            connection.send('prepared')
            while True:
                realization_id = connection.recv()
                if realization_id is None:
                    return
                connection.send((realization_id, worker.evaluate(realization_id)))


def _await_sessions(pairs, sessions):
    """Await transfer and preparation, retaining actual preparation failures."""
    untransferred = dict(pairs)
    connections = [parent for parent, child in pairs]
    pending = set(connections)
    while pending:
        for session in sessions:
            if session.done():
                session.result()
                raise RuntimeError('Evaluation worker session ended during startup')
        for connection in wait(pending, timeout=0.1):
            try:
                response = connection.recv()
            except (EOFError, OSError) as exc:
                raise _SessionDisconnected(connections.index(connection)) from exc
            if connection in untransferred:
                if response != 'ready':
                    raise RuntimeError('Invalid evaluation worker transfer response')
                untransferred.pop(connection).close()
            else:
                if response != 'prepared':
                    raise RuntimeError('Invalid evaluation worker preparation response')
                pending.remove(connection)


def _request_inventory(connection, session_index, realization_id):
    try:
        connection.send(realization_id)
    except (EOFError, OSError) as exc:
        raise _SessionDisconnected(session_index) from exc


def _session_batch(connections, sessions, ids):
    """Keep at most one in-flight inventory per session and yield in ID order."""
    remaining = iter(ids)
    active, ready = {}, {}
    for session_index, connection in enumerate(connections):
        realization_id = next(remaining, None)
        if realization_id is None:
            break
        _request_inventory(connection, session_index, realization_id)
        active[connection] = realization_id
    position = 0
    while active:
        for session in sessions:
            if session.done():
                session.result()  # Re-raise the actual worker exception, if any.
                raise RuntimeError('Evaluation worker session ended before shutdown')
        for connection in wait(active, timeout=0.1):
            try:
                realization_id, result = connection.recv()
            except (EOFError, OSError) as exc:
                # Resolving a future here can deadlock if another session is
                # blocked sending. Unwind, stop/drain all peers, then diagnose.
                raise _SessionDisconnected(connections.index(connection)) from exc
            if realization_id != active.pop(connection):
                raise RuntimeError('Evaluation worker returned an unexpected realization')
            ready[realization_id] = result
            following = next(remaining, None)
            if following is not None:
                _request_inventory(connection, connections.index(connection), following)
                active[connection] = following
        while position < len(ids) and ids[position] in ready:
            yield ready.pop(ids[position])
            position += 1


def _finish_sessions(connections, sessions, original_error):
    """Stop every session and drain in-flight replies before joining workers."""
    transport_errors = []
    for connection in connections:
        try:
            connection.send(None)
        except (OSError, EOFError) as exc:
            transport_errors.append(exc)
    readable = set(connections)
    # A model can be blocked sending a large result when another model fails.
    # Drain it so that it can receive shutdown and close its resources.
    while not all(session.done() for session in sessions):
        if not readable:
            wait_for_futures(sessions, timeout=0.1)
            continue
        for connection in wait(readable, timeout=0.1):
            try:
                connection.recv()
            except (OSError, EOFError):
                readable.remove(connection)
    errors = []
    ordered = list(sessions)
    if isinstance(original_error, _SessionDisconnected):
        ordered.insert(0, ordered.pop(original_error.session_index))
    for session in ordered:
        try:
            session.result()
        except BaseException as exc:
            if exc is not original_error:
                errors.append(exc)
    errors.extend(transport_errors)
    if errors:
        if original_error is None or isinstance(original_error, _SessionDisconnected):
            raise errors[0]
        for error in errors:
            logging.getLogger(__name__).error(
                'Evaluation worker cleanup also failed; preserving the original error',
                exc_info=(type(error), error, error.__traceback__),
            )


@contextmanager
def _evaluation_workers(args, workers):
    """Provide bounded batch evaluation with an explicit prepared lifetime."""
    if workers == 1:
        with _Worker(*args) as local:
            yield lambda ids: map(local.evaluate, ids)
        return
    context = multiprocessing.get_context('spawn')
    with ExitStack() as resources:
        pairs = []
        for _ in range(workers):
            pair = context.Pipe()
            pairs.append(pair)
            for connection in pair:
                resources.callback(connection.close)
        connections = [pair[0] for pair in pairs]
        with ProcessPoolExecutor(max_workers=workers, mp_context=context,
                                 initializer=_initialize_sessions,
                                 initargs=(tuple(pair[1] for pair in pairs),)) as executor:
            sessions = []
            startup = None
            original_error = None
            try:
                for index in range(workers):
                    sessions.append(executor.submit(_run_worker_session, index, args))
                startup = executor.submit(_sessions_started)
                _await_sessions(pairs, sessions)
                yield lambda ids: _session_batch(connections, sessions, ids)
            except BaseException as exc:
                original_error = exc
                raise
            finally:
                for parent, child in pairs:
                    child.close()
                _finish_sessions(connections[:len(sessions)],
                                 sessions + ([startup] if startup is not None else []), original_error)


def _read_yaml(path):
    raw = path.read_bytes()
    return yaml.load(raw.decode('utf-8-sig'), Loader=_UniqueConfigLoader), sha256(raw).hexdigest()


def _publish(path, payload):
    """Publish immutable JSON; interrupted publication can be retried."""
    _publish_bytes(path, (_json(payload) + '\n').encode('ascii'))


def _publish_bytes(path, raw):
    if path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError(f'Existing stream output differs: {path}')
        return
    tmp = path.with_suffix('.tmp')
    # Temporary files belong to this dedicated run directory, never follow links.
    if tmp.exists():
        if tmp.is_symlink() or not tmp.is_file():
            raise ValueError(f'Unsafe temporary output: {tmp}')
        tmp.unlink()
    with tmp.open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())
    replace_with_windows_retry(tmp, path)


def stream_ensemble(strategy_path, evaluation_path, output_dir, *, retention='compact',
                    workers=1, batch_size=16, resume=False, budget_usd=None,
                    detail_ids=(), spatial=True, quantile_sample_size=0, retain_metrics=None,
                    cost_effectiveness=None):
    """Run a fixed-inventory experiment without materializing an inventory ensemble.

    A SQLite transaction commits one verified batch's accumulator and optional
    records together. On resume the uncommitted batch is recomputed. All models
    must reset state per call and depend only on declared inputs and supplied RNG.
    """
    workers = integer(workers, 'workers', 1)
    batch_size = integer(batch_size, 'batch_size', 1)
    quantile_sample_size = integer(quantile_sample_size, 'quantile_sample_size')
    if retention not in ('summary', 'compact', 'detailed'):
        raise ValueError('retention must be summary, compact or detailed')
    if type(spatial) is not bool:
        raise ValueError('spatial must be boolean')
    budget = finite(budget_usd, 'budget_usd', nonnegative=True) if budget_usd is not None else None
    source, evaluation = (Path(p).resolve(strict=True) for p in (strategy_path, evaluation_path))
    raw_strategy, strategy_hash = _read_yaml(source)
    config, evaluation_hash = _read_yaml(evaluation)
    fields(config, {'schema_version', 'evaluation_base_seed', 'factory', 'metrics'},
           {'parameters', 'input_files', 'experiment', 'targets', 'trajectory'}, 'evaluation configuration')
    if integer(config['schema_version'], 'schema_version') != EVALUATION_SCHEMA_VERSION:
        raise ValueError('Unsupported evaluation configuration schema')
    seed = integer(config['evaluation_base_seed'], 'evaluation_base_seed', high=2**64-1)
    metrics = parse_metrics(config['metrics'])
    targets = parse_targets(config.get('targets', []), metrics)
    trajectory_config = trajectories.parse_trajectory(config.get('trajectory'), metrics, targets)
    effectiveness = _objective(cost_effectiveness, metrics, effectiveness=True) if cost_effectiveness is not None else None
    metric_names = {m.name for m in metrics}
    retained = sorted(metric_names if retain_metrics is None else {text(m, 'retained metric') for m in retain_metrics})
    if not set(retained) <= metric_names or (retention != 'compact' and retain_metrics is not None):
        raise ValueError('retain_metrics must select declared metrics in compact mode')
    factory = text(config['factory'], 'factory')
    if not re.fullmatch(r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*', factory):
        raise ValueError('factory must be an importable module:callable')
    parameters, inputs = config.get('parameters', {}), config.get('input_files', {})
    if not isinstance(parameters, dict) or not isinstance(inputs, dict):
        raise ValueError('parameters and input_files must be mappings')
    experiment = parse_experiment(config['experiment'], parameters) if 'experiment' in config else None
    assets = evaluation_input_paths(config, evaluation.parent)
    landscape_sources = strategy_sources(raw_strategy, source.parent)
    out = Path(output_dir).resolve()
    validate_output_paths([out], [source, evaluation, Path(__file__).resolve().parents[1],
                                 external_factory_source(factory), *assets.values(), *landscape_sources,
                                 *(p for x in [*assets.values(), *landscape_sources] for p in sqlite_companions(x))])

    def snapshot():
        if (evaluation_input_paths(config, evaluation.parent) != assets
                or strategy_sources(raw_strategy, source.parent) != landscape_sources):
            raise ValueError('Input references changed during execution')
        return {'strategy': _file_content_sha256(source), 'evaluation': _file_content_sha256(evaluation),
                'landscape_sources': {str(p): _source_hash(p) for p in landscape_sources},
                'assets': _snapshot_assets(assets), 'software': scientific_software_manifest(factory)}

    provenance = snapshot()
    if provenance['strategy'] != strategy_hash or provenance['evaluation'] != evaluation_hash:
        raise ValueError('Configuration changed during preparation')
    validate_output_paths([out], [Path(f['path']) for rows in provenance['assets'].values() for f in rows])
    absolute = absolute_strategy_paths(raw_strategy, source.parent)
    if strategy_sources(absolute, source.parent) != landscape_sources:
        raise ValueError("Strategy input paths changed during preparation")
    resolved = resolve_strategy(absolute, source.parent)
    strategy = ImplementationStrategy(resolved)
    ids = experiment.inventory_ids if experiment and experiment.inventory_ids is not None else range(1, strategy.n_realizations+1)
    if max(ids) > strategy.n_realizations:
        raise ValueError('Requested inventory_id does not exist in strategy')
    detailed = sorted(set(integer(i, 'detail_id', 1, strategy.n_realizations) for i in detail_ids))
    if any(i not in ids for i in detailed):
        raise ValueError('Detailed inventory ID is not selected for evaluation')
    if snapshot() != provenance:
        raise ValueError('Inputs changed during strategy preparation')
    copies = {'strategy.yaml': source.read_bytes(), 'evaluation.yaml': evaluation.read_bytes(),
              'resolved_strategy.yaml': yaml.safe_dump(resolved, sort_keys=False, allow_unicode=True).encode('utf-8')}
    copy_hashes = {name: sha256(raw).hexdigest() for name,raw in copies.items()}
    if copy_hashes['strategy.yaml'] != strategy_hash or copy_hashes['evaluation.yaml'] != evaluation_hash:
        raise ValueError('Configuration changed during preparation')
    identity = {'schema_version': 1, 'kind': 'bmp_streaming_ensemble', 'provenance': provenance,
                'strategy_path': str(source), 'evaluation_path': str(evaluation),
                'configuration_sha256': copy_hashes, 'landscape_sha256': strategy.landscape_sha256,
                'retention': retention, 'detail_ids': detailed, 'spatial': spatial, 'budget_usd': budget,
                'cost_effectiveness': effectiveness,
                'quantile_sample_size': quantile_sample_size, 'retained_metrics': retained if retention == 'compact' else None,
                'metrics': [asdict(m) for m in metrics], 'targets': targets,
                'inventory_seed_policy': SEED_POLICY,
                'evaluation_seed_policy': EXPERIMENT_SEED_POLICY if experiment else EVALUATION_SEED_POLICY,
                'requested_inventories': len(ids),
                'requested_evaluations': len(ids)*(experiment.parameter_sets*experiment.replicates if experiment else 1),
                'experiment': asdict(experiment) if experiment else None,
                'sampled_parameters': {str(o): draw_parameter_set(experiment, seed, o)
                                       for o in range(1, experiment.parameter_sets+1)} if experiment else {}}
    fingerprint = _hash(identity)
    path = out / 'stream.sqlite'
    if resume:
        if not path.is_file() or path.is_symlink():
            raise ValueError('No streaming checkpoint to resume')
        if any(not (out / name).is_file() or _file_content_sha256(out / name) != digest
               for name,digest in copy_hashes.items()):
            raise ValueError('Streaming configuration snapshot differs')
        published = out / 'run_manifest.json'
        if published.exists():
            _require_stable_database(path)
            existing = decode_json(published.read_bytes())
            if (existing.get('fingerprint') != fingerprint or existing.get('status') != 'complete'
                    or _file_content_sha256(path) != existing.get('database_sha256')
                    or _file_content_sha256(out / 'summary.json') != existing.get('summary_sha256')):
                raise ValueError('Completed streaming outputs or run inputs differ')
            return published
    else:
        if out.exists() and (not out.is_dir() or any(out.iterdir())):
            raise ValueError('Streaming output directory must be new or empty')
        out.mkdir(parents=True, exist_ok=True)
        for name, raw in copies.items():
            _publish_bytes(out / name, raw)
        with path.open('xb'):
            pass
    with closing(sqlite3.connect(path, timeout=1)) as db:
        db.execute('PRAGMA synchronous=FULL')
        if not resume:
            with db:
                db.execute('CREATE TABLE checkpoint (id INTEGER PRIMARY KEY CHECK(id=1), fingerprint TEXT, metadata TEXT, next_index INTEGER, status TEXT, state TEXT, rng_policy TEXT)')
                db.execute('CREATE TABLE evaluations (inventory_id INTEGER, parameter_set_id INTEGER, replicate_id INTEGER, payload TEXT, PRIMARY KEY(inventory_id, parameter_set_id, replicate_id))')
                db.execute('CREATE TABLE inventories (inventory_id INTEGER PRIMARY KEY, payload TEXT)')
                db.execute('INSERT INTO checkpoint VALUES (1,?,?,0,?,?,NULL)',
                           (fingerprint, _json(identity), 'running', _json(streaming_summary.new_state())))
        def checkpoint():
            row = db.execute('SELECT fingerprint,metadata,next_index,status,state,rng_policy FROM checkpoint WHERE id=1').fetchone()
            if not row or row[0] != fingerprint or _hash(decode_json(row[1])) != fingerprint:
                raise ValueError('Streaming checkpoint inputs, software or retention settings differ')
            if row[3] == 'invalid':
                raise ValueError('Streaming checkpoint invalidated by changed inputs; start a fresh run')
            integer(row[2], 'checkpoint progress', 0, len(ids))
            state = decode_json(row[4])
            if state['n'] != row[2]:
                raise ValueError('Streaming checkpoint progress mismatch')
            return row[2], row[3], state, row[5]
        index, status, state, policy = checkpoint()
        if status not in ('running', 'complete') or (status == 'complete' and index != len(ids)):
            raise ValueError('Invalid streaming checkpoint status')
        if index < len(ids):
            args = (resolved, config, assets)
            # Spawn is portable and prevents inheriting mutable scientific state.
            with _evaluation_workers(args, workers) as evaluate_batch:
                while index < len(ids):
                    # A transaction protects both progress and retained records, even if a worker fails.
                    db.execute('BEGIN IMMEDIATE')
                    changed = False
                    try:
                        if checkpoint()[0] != index:
                            raise ValueError('Another writer advanced this streaming checkpoint')
                        if snapshot() != provenance:
                            db.execute("UPDATE checkpoint SET status='invalid' WHERE id=1")
                            db.commit()
                            raise ValueError('Streaming inputs changed; checkpoint invalidated')
                        batch = ids[index:min(index+batch_size, len(ids))]
                        results = evaluate_batch(batch)
                        for i, (inventory, rows, current_policy) in zip(batch, results):
                            encoded_policy = _json(current_policy)
                            if policy is None:
                                policy = encoded_policy
                            if policy != encoded_policy:
                                raise ValueError('Evaluator RNG policy changed during streaming execution')
                            streaming_summary.update(state, inventory, rows, metrics, targets, budget, spatial,
                                                     [p['cps'] for p in resolved['practices']], quantile_sample_size, effectiveness)
                            if trajectory_config is not None:
                                for row in rows:
                                    trajectories.update(state.setdefault('trajectories', {}), trajectory_config, inventory, row, targets)
                            keep_detail = retention == 'detailed' or i in detailed
                            if keep_detail:
                                db.execute('INSERT INTO inventories VALUES (?,?)', (i, _json(inventory)))
                            if retention != 'summary' or keep_detail:
                                db.executemany('INSERT INTO evaluations VALUES (?,?,?,?)',
                                    ((i, row.get('parameter_set_id',1), row.get('replicate_id',1),
                                      _json(row if keep_detail else {**{k: v for k,v in row.items() if k != 'bmp_impacts'}, 'values': {k: v for k,v in row['values'].items() if k in retained}}))
                                     for row in rows))
                        try:
                            changed = snapshot() != provenance
                        except Exception:
                            changed = True
                            raise
                        if changed:
                            raise ValueError('Streaming inputs changed during execution')
                        index += len(batch)
                        db.execute('UPDATE checkpoint SET next_index=?,state=?,rng_policy=? WHERE id=1', (index, _json(state), policy))
                        db.commit()
                    except BaseException:
                        db.rollback()
                        # A failed worker must not hide a detected provenance change.
                        try:
                            stable = snapshot() == provenance
                        except Exception:
                            stable = False
                        if changed or not stable:
                            with db:
                                db.execute("UPDATE checkpoint SET status='invalid' WHERE id=1")
                        raise
        db.execute('BEGIN IMMEDIATE')
        try:
            index, status, state, policy = checkpoint()
            if index != len(ids) or snapshot() != provenance:
                db.execute("UPDATE checkpoint SET status='invalid' WHERE id=1")
                db.commit()
                raise ValueError('Streaming inputs changed or checkpoint incomplete')
            if any(_file_content_sha256(out / name) != digest for name,digest in copy_hashes.items()):
                raise ValueError('Streaming configuration snapshot changed')
            summary = streaming_summary.report(state, resolved, metrics, targets, budget, spatial, experiment, effectiveness)
            if trajectory_config is not None:
                summary['trajectories'] = trajectories.report(state['trajectories'], trajectory_config, targets)
            summary.update(schema_version=1, kind='bmp_streaming_summary', metrics_schema=identity['metrics'])
            _publish(out / 'summary.json', summary)
            db.execute("UPDATE checkpoint SET status='complete' WHERE id=1")
            db.commit()
        except BaseException:
            db.rollback()
            raise
    manifest = {**identity, 'status': 'complete', 'completed_inventories': len(ids),
                'completed_evaluations': summary['n_evaluations'], 'evaluator_rng_policy': decode_json(policy),
                'fingerprint': fingerprint, 'summary_sha256': _file_content_sha256(out / 'summary.json'),
                'database_sha256': _file_content_sha256(path)}
    _publish(out / 'run_manifest.json', manifest)
    return out / 'run_manifest.json'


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
    summary = decode_json((root / 'summary.json').read_bytes())
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
        checkpoint = db.execute('SELECT fingerprint,metadata,next_index,status,rng_policy FROM checkpoint WHERE id=1').fetchone()
    if checkpoint is None:
        raise ValueError('Missing streaming checkpoint')
    fingerprint, metadata, count, status, policy = checkpoint
    identity = decode_json(metadata)
    expected = {**identity, 'status': 'complete', 'completed_inventories': count,
                'completed_evaluations': identity['requested_evaluations'],
                'evaluator_rng_policy': decode_json(policy), 'fingerprint': fingerprint,
                'summary_sha256': manifest['summary_sha256'], 'database_sha256': manifest['database_sha256']}
    if (status != 'complete' or fingerprint != _hash(identity) or manifest != expected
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('strategy')
    parser.add_argument('evaluation')
    parser.add_argument('output_dir')
    parser.add_argument('--retention', choices=['summary','compact','detailed'], default='compact')
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--batch-size', type=int, default=16)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--budget-usd', type=float)
    parser.add_argument('--detail-id', action='append', type=int, default=[])
    parser.add_argument('--no-spatial', action='store_true')
    parser.add_argument('--quantile-sample-size', type=int, default=0, help='Bounded pooled quantile reservoir per metric/location/quantity')
    parser.add_argument('--cost-effectiveness', nargs=3, metavar=('METRIC','LOCATION','DIRECTION'),
                        help='Cost per beneficial paired change; direction increase or decrease')
    parser.add_argument('--retain-metric', action='append', help='Compact mode: retain only these metric names (repeatable)')
    args = parser.parse_args(argv)
    effectiveness = (dict(zip(('metric','location','direction'), args.cost_effectiveness), quantity='change')
                     if args.cost_effectiveness else None)
    try:
        result = stream_ensemble(args.strategy, args.evaluation, args.output_dir, retention=args.retention,
                                 workers=args.workers, batch_size=args.batch_size, resume=args.resume,
                                 budget_usd=args.budget_usd, detail_ids=args.detail_id, spatial=not args.no_spatial,
                                 quantile_sample_size=args.quantile_sample_size, retain_metrics=args.retain_metric,
                                 cost_effectiveness=effectiveness)
    except (OSError, ValueError, ImportError, sqlite3.Error, yaml.YAMLError) as exc:
        parser.exit(2, f'Error: {exc}\n')
    print(result)
    return 0


if __name__ == '__main__':
    sys.exit(main())
