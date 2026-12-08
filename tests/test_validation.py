"""Regression tests for validation."""

from __future__ import annotations
from basin_bmp_sim.config.annual import strategy, tables


import pandas as pd
import pytest

from basin_bmp_sim.config.annual.strategy import load_bmp_selection_probabilities
from basin_bmp_sim.domain.annual_input_keys import DATA_PARCELS
from basin_bmp_sim.config.annual.spatial import _build_parcel_down_map
from basin_bmp_sim.science.annual.inputs import PreparedAnnualInputs


class DummyLogger:
    """Test double implementing Dummy Logger."""
    def log(self, *args, **kwargs):
        """Accept a log message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None

    def info(self, *args, **kwargs):
        """Accept a info-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None

    def warning(self, *args, **kwargs):
        """Accept a warning-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None
    def verbose(self, *args, **kwargs):
        """Accept a verbose-level message in the test logger.

        Parameters
        ----------
        *args : tuple
            Positional arguments accepted by the fixture or patched callable.
        **kwargs : dict
            Keyword options used to configure the synthetic input or patched call.
        """
        return None


def test_load_parcel_selection_rejects_empty_parcels() -> None:
    """Verify load parcel selection rejects empty parcels."""
    with pytest.raises(ValueError, match="No parcels available"):
        strategy._load_parcel_selection({}, pd.DataFrame(columns=["pid"]), DummyLogger())


def test_load_parcel_selection_normalizes_selection_weights(monkeypatch) -> None:
    """Verify load parcel selection normalizes selection weights.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    parcels = pd.DataFrame({"pid": [1, 2, 3]})
    weights = pd.DataFrame({"pid": [1, 2, 3], "value": [1.0, 3.0, 1.0]})
    monkeypatch.setattr(tables, "_load_fixed_numeric_variable_table", lambda *args, **kwargs: weights)
    loaded = strategy._load_parcel_selection({}, parcels, DummyLogger())
    probs = dict(zip(loaded["pid"].astype(str), loaded["probability"]))
    assert probs == pytest.approx({"1": 0.2, "2": 0.6, "3": 0.2})


def test_load_parcel_selection_rejects_negative_weight(monkeypatch) -> None:
    """Verify load parcel selection rejects negative weight.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Fixture for temporarily replacing attributes, paths or environment values.
    """
    parcels = pd.DataFrame({"pid": [1, 2]})
    weights = pd.DataFrame({"pid": [1, 2], "value": [1.0, -1.0]})
    monkeypatch.setattr(tables, "_load_fixed_numeric_variable_table", lambda *args, **kwargs: weights)
    with pytest.raises(ValueError, match="finite and >= 0"):
        strategy._load_parcel_selection({}, parcels, DummyLogger())

def test_downstream_single_destination_and_reverse_in_memory():
    """Verify downstream single destination and reverse in memory."""
    edges = pd.DataFrame({'pid':['4','5','9'], 'pid_down':['9','9','10']})
    mapping = _build_parcel_down_map(edges, ['4','5','9','10'])
    assert mapping == {'4':'9', '5':'9', '9':'10', '10':None}


def test_downstream_rejects_compound_ids():
    """Verify downstream rejects compound ids."""
    rows = pd.DataFrame({'pid':['9'], 'pid_down':['4,5']})
    with pytest.raises(ValueError, match='comma-separated'):
        _build_parcel_down_map(rows, ['4','5','9'])


def test_downstream_rejects_two_targets_even_when_duplicated():
    """Verify downstream rejects two targets even when duplicated."""
    rows = pd.DataFrame({'pid':['9','9'], 'pid_down':['4','5']})
    with pytest.raises(ValueError, match='more than one downstream'):
        _build_parcel_down_map(rows, ['4','5','9'])


def test_downstream_unknown_ids_rejected():
    """Verify downstream unknown ids rejected."""
    rows = pd.DataFrame({'pid':['9'], 'pid_down':['missing']})
    with pytest.raises(ValueError, match='missing'):
        _build_parcel_down_map(rows, ['4','9'])


def test_downstream_integer_ids():
    """Verify downstream integer ids."""
    rows = pd.DataFrame({'pid':[1], 'pid_down':[2]})
    assert _build_parcel_down_map(rows, ['1','2']) == {'1':'2','2':None}


def test_load_bmp_selection_probabilities_rejects_invalid_probabilities(tmp_path) -> None:
    """Verify load BMP selection probabilities rejects invalid probabilities.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    bmp_sel = tmp_path / "bmp_sel.csv"
    pd.DataFrame({"cps": [329, 412], "probability": [0.8, -0.2]}).to_csv(bmp_sel, index=False)

    with pytest.raises(ValueError, match="nonnegative"):
        load_bmp_selection_probabilities(bmp_sel, [329, 412], DummyLogger())

def test_load_bmp_selection_probabilities_rejects_missing_cps_rows(tmp_path) -> None:
    """Verify load BMP selection probabilities rejects missing cps rows.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated temporary directory provided by pytest.
    """
    bmp_sel = tmp_path / "bmp_sel.csv"
    pd.DataFrame({"cps": [329], "probability": [1.0]}).to_csv(bmp_sel, index=False)

    with pytest.raises(ValueError, match="missing probability rows"):
        load_bmp_selection_probabilities(bmp_sel, [329, 412], DummyLogger())

def test_prepare_lookup_tables_rejects_duplicate_parcel_ids() -> None:
    """Verify prepare lookup tables rejects duplicate parcel ids."""
    data = {
        DATA_PARCELS: pd.DataFrame(
            {
                "pid": ["p1", "p1"],
                "area_ha": [1.0, 2.0],
                "perim_m": [10.0, 20.0],
            }
        )
    }
    with pytest.raises(ValueError, match="Duplicate parcel IDs"):
        PreparedAnnualInputs.from_loaded({}, data, DummyLogger())


def test_config_rejects_legacy_per_file_parcel_and_outlet_keys() -> None:
    """Verify config rejects legacy per file parcel and outlet keys."""
    from basin_bmp_sim.config.annual.settings import validate_config

    cfg = {
        "n_scenarios": 1,
        "buffer_depth_ft": 25.0,
        "bmp_fail_rate": 0.0,
        "bmp_fail_reduction": 0.25,
        "parcel_out": "parcel_out.csv",
    }
    with pytest.raises(ValueError, match="Legacy per-file parcel/outlet configuration keys"):
        validate_config(cfg)


def test_config_rejects_legacy_plet_file_keys() -> None:
    """Verify config rejects legacy PLET file keys."""
    from basin_bmp_sim.config.annual.settings import validate_config

    cfg = {
        "n_scenarios": 1,
        "buffer_depth_ft": 25.0,
        "bmp_fail_rate": 0.0,
        "bmp_fail_reduction": 0.25,
        "load_generation": {"mode": "plet_rusle", "plet_inputs": "plet_inputs.csv"},
    }
    with pytest.raises(ValueError, match="Legacy load_generation file keys"):
        validate_config(cfg)
