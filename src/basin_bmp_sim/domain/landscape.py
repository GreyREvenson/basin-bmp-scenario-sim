"""Physical identifiers and order-independent fingerprints of prepared parcel landscapes."""
from hashlib import sha256
import json

from basin_bmp_sim.common.validation import text


def normalize_landscape_id(value, label="parcel pid") -> str:
    """Preserve textual identifiers, including leading zeros, and stringify integer IDs."""
    return str(value) if type(value) is int else text(value, label)


def landscape_fingerprint(ids, areas, perimeters, downstream):
    """Hash exact normalized numeric dimensions and downstream IDs, not raw geometry."""
    rows = sorted((str(pid), float(area).hex(), float(perim).hex(), downstream[str(pid)])
                  for pid, area, perim in zip(ids, areas, perimeters))
    return sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def fingerprint_upstream(ids, areas, perimeters, upstream):
    downstream = dict.fromkeys(map(str, ids))
    for i, sources in enumerate(upstream):
        for source in sources:
            downstream[str(ids[source])] = str(ids[i])
    return landscape_fingerprint(ids, areas, perimeters, downstream)
