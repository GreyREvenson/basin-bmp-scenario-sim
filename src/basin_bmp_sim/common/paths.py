"""Model-independent filesystem path protection."""
from pathlib import Path
from time import sleep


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


def confined_child(root: Path, relative: str | Path) -> Path:
    """Return a study-owned child without following symlink redirections."""
    path = root / relative
    if path.resolve() != path or root not in path.parents:
        raise ValueError(f"Unsafe study output path: {path}")
    return path


def replace_with_windows_retry(source: Path, destination: Path) -> None:
    """Atomically publish, retrying bounded Windows sharing/access conflicts.

    Windows may transiently deny replacement while another process scans or
    reads the destination. Never delete the old file to force replacement:
    that would sacrifice atomic publication. Other OS errors are propagated.
    """
    for attempt in range(7):
        try:
            source.replace(destination)
            return
        except PermissionError as exc:
            if getattr(exc, "winerror", None) not in (5, 32) or attempt == 6:
                raise
            sleep(0.05 * 2 ** attempt)
