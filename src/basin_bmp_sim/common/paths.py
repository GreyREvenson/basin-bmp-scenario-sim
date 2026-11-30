"""Model-independent filesystem path protection."""
from pathlib import Path


def _resolved(path) -> Path:
    return Path(path).expanduser().resolve()


def _overlap(a: Path, b: Path) -> bool:
    if a == b or a in b.parents or b in a.parents:
        return True
    return a.exists() and b.exists() and a.samefile(b)


def validate_output_paths(outputs, inputs) -> None:
    """Reject output/output or output/input overlap, including directory roots."""
    destinations = [_resolved(p) for p in outputs if p is not None]
    protected = [_resolved(p) for p in inputs if p is not None]
    for index, path in enumerate(destinations):
        for other in protected + destinations[:index]:
            if _overlap(path, other):
                raise ValueError(f"Output paths must not overwrite or overlap inputs or other outputs: {path} and {other}")
