"""Keep recorded annual realizations readable across internal module renames."""
from pathlib import Path

from basin_bmp_sim.outputs.annual_replay import AnnualReplayRecord


def test_coupled_replay_roundtrip_preserves_version1_bytes(tmp_path):
    # Captured with the unmodified uploaded branch before the Phase 57 rename,
    # using the existing mixed_budget case with seed 12345. This protects the
    # saved contract independently of the current generator and serializer.
    """Verify coupled replay roundtrip preserves version1 bytes.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    source = Path(__file__).parent / "golden" / "coupled_replay_v1.json"
    replay = AnnualReplayRecord.load(source)
    destination = tmp_path / "replay.json"
    replay.save(destination)
    assert destination.read_bytes() == source.read_bytes()
