"""Portable identities of configured evaluator/study verification inputs.

Absolute checkout/output locations are excluded. Configuration text and source
code normalize CRLF to LF; scientific assets retain exact bytes. External
entrypoint source is identified, but undeclared transitive dependencies are
not discovered or executed by this module.
"""
from __future__ import annotations

from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path
import platform

from basin_bmp_sim.common.provenance import external_factory_source
from basin_bmp_sim.verification.study_inputs import prepare_verification_study


def canonical_bytes(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False,
                      ensure_ascii=True).encode('ascii')


def content_digest(value) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _text_digest(path: Path) -> str:
    return sha256(path.read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def evaluator_source_sha256(factory: str) -> str:
    """Identify the installed entrypoint without executing evaluator code."""
    source = external_factory_source(factory)
    if source is None:
        raise ValueError('Verification requires a locatable evaluator factory entrypoint file')
    return _text_digest(source) if source.suffix.lower() in {'.py', '.pyw'} else sha256_file(source)


def evaluation_contract_sha256() -> str:
    package = Path(__file__).resolve().parents[1]
    owners = ('contracts/evaluation.py', 'domain/inventory.py', 'execution/evaluation.py')
    return content_digest({name: _text_digest(package / name) for name in owners})


def framework_source_sha256() -> str:
    """Hash installed framework source/data independently of checkout path/EOL."""
    package = Path(__file__).resolve().parents[1]
    return content_digest({p.relative_to(package).as_posix(): _text_digest(p)
                           for p in sorted(package.rglob('*'))
                           if p.is_file() and p.suffix in {'.py', '.json', '.csv'}})


def runtime_identity() -> dict:
    versions = {}
    for name in ('numpy', 'pandas', 'PyYAML', 'matplotlib'):
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = None
    return {'python': platform.python_version(), 'implementation': platform.python_implementation(),
            'distributions': versions}


def source_identity(study_path) -> dict:
    """Bind evidence to source, declared assets, and all study configurations.

    Inline parameters and factory names are covered by configuration identity.
    An evaluator with no file assets is valid. Asset labels and paths relative
    to each declared asset root preserve identity across machines.
    """
    prepared = prepare_verification_study(study_path)
    plan = prepared.plan
    configurations = {'study': _text_digest(prepared.source),
                      'evaluation': _text_digest(Path(plan['evaluation']))}
    for row in plan['strategies']:
        if 'inline_strategy' not in row:
            configurations['strategy:' + row['name']] = _text_digest(Path(row['strategy']))
    assets = []
    landscape_indexes = {}
    for label, root in prepared.inputs.items():
        root = Path(root)
        if label.startswith('landscape:'):
            # Study's internal label includes an absolute path. Its ordered
            # strategy input declaration supplies a portable semantic label.
            name = label.split(':', 2)[1]
            index = landscape_indexes.get(name, 0)
            landscape_indexes[name] = index + 1
            portable_label = f'landscape:{name}:{index}'
        else:
            portable_label = label
        members = []
        for row in plan['assets'][label]:
            path = Path(row['path'])
            relative = path.relative_to(root).as_posix() if root.is_dir() else path.name
            members.append({'member': relative, 'sha256': row['sha256']})
        assets.append({'label': portable_label, 'files': sorted(members, key=lambda r: r['member'])})
    factory = prepared.config['factory']
    return {
        'configuration_sha256': content_digest(configurations),
        'scientific_inputs_sha256': content_digest(sorted(assets, key=lambda r: r['label'])),
        'evaluation_contract_sha256': evaluation_contract_sha256(),
        'framework_source_sha256': framework_source_sha256(),
        'evaluator_source_sha256': evaluator_source_sha256(factory),
    }
