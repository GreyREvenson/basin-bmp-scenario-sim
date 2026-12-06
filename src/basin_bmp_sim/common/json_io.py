"""Strict JSON exchange and atomic output publication."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from basin_bmp_sim.common.paths import replace_with_windows_retry


def _dump_json(stream, payload):
    json.dump(payload, stream, indent=2, allow_nan=False)
    stream.write("\n")


def write_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        _dump_json(stream, payload)


def replace_reserved_json(path: Path, payload: Any) -> None:
    """Complete a reserved manifest using the same file mode as its initial write."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    stream = temporary.open("x", encoding="utf-8")
    try:
        with stream:
            _dump_json(stream, payload)
            stream.flush()
            os.fsync(stream.fileno())
        replace_with_windows_retry(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def decode_json(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key {key!r}")
            result[key] = value
        return result

    def invalid(token):
        raise ValueError(f"Nonfinite JSON constant {token}")

    return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)


def canonical_json(value: Any) -> str:
    """Encode a compact, sorted JSON record with ASCII escapes."""
    return json.dumps(value, allow_nan=False, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def publish_json(path: Path, payload: Any) -> None:
    """Publish an immutable canonical JSON file with a single LF terminator."""
    publish_bytes(path, (canonical_json(payload) + "\n").encode("ascii"))


def publish_bytes(path: Path, raw: bytes) -> None:
    """Publish immutable bytes and accept an identical file on retry."""
    if path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError(f"Existing stream output differs: {path}")
        return
    temporary = path.with_suffix(".tmp")
    # A crashed run may have left this dedicated staging file behind.
    if temporary.exists():
        if temporary.is_symlink() or not temporary.is_file():
            raise ValueError(f"Unsafe temporary output: {temporary}")
        temporary.unlink()
    stream = temporary.open("xb")
    try:
        with stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        replace_with_windows_retry(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_json_atomic(path: Path, value: Any) -> None:
    """Write a complete JSON file by atomic same-directory replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
            _dump_json(file, value)
            file.flush()
            os.fsync(file.fileno())
        replace_with_windows_retry(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
