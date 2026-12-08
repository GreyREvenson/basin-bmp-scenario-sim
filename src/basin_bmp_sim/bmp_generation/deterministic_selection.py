"""Legacy deterministic BMP type selection order."""
from __future__ import annotations
from typing import List, Optional, Tuple

def _next_deterministic_bmp_type(
    bmp_types: List[int], already_applied: set[int], cursor: int
) -> Tuple[Optional[int], int]:
    """Select the next BMP type in sequence that remains available.

    Parameters
    ----------
    bmp_types : List[int]
        Available practice codes in their configured order.
    already_applied : set[int]
        Practice codes already implemented at the selected site.
    cursor : int
        Current position in the deterministic practice-selection sequence.

    Returns
    -------
    Tuple[Optional[int], int]
        The next BMP type in sequence that remains available.
    """
    for offset in range(len(bmp_types)):
        type_index = (cursor + offset) % len(bmp_types)
        cps = bmp_types[type_index]
        if cps not in already_applied:
            return cps, type_index + 1
    return None, cursor
