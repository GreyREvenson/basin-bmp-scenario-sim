"""Strict JSON exchange and exclusive output creation."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from basin_bmp_sim.common.paths import replace_with_windows_retry


def write_json(path, payload):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, allow_nan=False)
        stream.write("\n")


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


def write_json_atomic(path: Path, value: Any) -> None:
    """Write a complete JSON file by atomic same-directory replacement."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f".{path.name}.", suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
            json.dump(value, file, indent=2, allow_nan=False)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())
        replace_with_windows_retry(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
