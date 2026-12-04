from __future__ import annotations

from types import SimpleNamespace

import pandas as pd
import pytest

from basin_bmp_sim.science.bmp_response.sampling import _sample_efficiency_map
from basin_bmp_sim.config.keys import CFG_BMP_EFFICIENCY
from basin_bmp_sim.config.annual.bmp_response import _load_bmp_efficiency


class RecordingLogger:
    def __init__(self) -> None:
        self.verbose_messages: list[str] = []
        self.warning_messages: list[str] = []

    def verbose(self, message, *args, **kwargs) -> None:
        self.verbose_messages.append(str(message))

    def warning(self, message, *args, **kwargs) -> None:
        self.warning_messages.append(str(message))


def test_loader_preserves_explicit_pathways_without_inventing_rows(tmp_path):
    path = tmp_path / "efficiency.csv"
    pd.DataFrame([
        {"cps": 340, "pollutant": "TN", "pathway": "surface", "value": .25},
        {"cps": 340, "pollutant": "TN", "pathway": "custom", "value": .10},
    ]).to_csv(path, index=False)
    loaded = _load_bmp_efficiency({CFG_BMP_EFFICIENCY: str(path)}, [340], ["TN"], RecordingLogger())
    assert loaded.set_index("pathway")["value"].to_dict() == {"surface": .25, "custom": .10}
    from basin_bmp_sim.config.validation.statistical import validate_statistical_efficiency_coverage
    validate_statistical_efficiency_coverage(loaded, [340], ["TN"], ["surface", "custom"])
    with pytest.raises(ValueError, match="missing required statistical-mode coverage"):
        validate_statistical_efficiency_coverage(loaded, [340, 590], ["TN"], ["surface", "custom"])


def test_loader_defers_missing_pathway_to_scientific_formulation(tmp_path):
    path = tmp_path / "efficiency.csv"
    pd.DataFrame([{"cps": 340, "pollutant": "TN", "value": .35}]).to_csv(path, index=False)
    logger = RecordingLogger()
    loaded = _load_bmp_efficiency({CFG_BMP_EFFICIENCY: str(path)}, [340], ["TN"], logger)
    assert "pathway" not in loaded
    from basin_bmp_sim.config.annual.bmp_response import _complete_plet_bmp_efficiency_coverage
    completed = _complete_plet_bmp_efficiency_coverage(loaded, [340], ["TN"], logger)
    assert completed.set_index("pathway")["value"].to_dict() == {"surface": .35, "subsurface": 0.}


def test_efficiency_sampler_rejects_incomplete_internal_pathway_state() -> None:
    model = SimpleNamespace(
        pollutants=["TN"],
        bmp_efficiency_stats={340: [{"surface": {"value": 0.25}}]},
        _sample_from_stats=lambda stats, kind: float(stats["value"]),
    )

    with pytest.raises(ValueError, match="missing pathways"):
        _sample_efficiency_map(model, 340, 0)
