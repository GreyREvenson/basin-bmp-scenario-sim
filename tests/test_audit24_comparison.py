"""Prevent native-output comparisons from accepting changed IDs or empty runs."""

from pathlib import Path
import runpy

import pandas as pd
import pytest


COMPARE = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts" / "compare_model_results.py")
)["compare"]


def test_adjacent_int64_identifiers_never_compare_equal(tmp_path):
    """Compare distinct 64-bit identifiers exactly even with loose tolerances.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    pd.DataFrame({"pid": [2**53], "load": [1.0]}).to_parquet(left / "loads.parquet")
    pd.DataFrame({"pid": [2**53 + 1], "load": [1.0]}).to_parquet(right / "loads.parquet")
    assert COMPARE(left, right, 1.0, 1.0) == 1


def test_nullable_integer_and_float_identifier_comparison_is_lossless(tmp_path):
    """Avoid NumPy scalar coercion when identifier storage dtypes differ.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    pd.DataFrame({"pid": pd.Series([2**53 + 1, None], dtype="Int64")}).to_parquet(left / "ids.parquet")
    pd.DataFrame({"pid": pd.Series([float(2**53), None], dtype="Float64")}).to_parquet(right / "ids.parquet")
    assert COMPARE(left, right, 0.0, 0.0) == 1


def test_floating_outputs_still_use_declared_tolerance(tmp_path):
    """Retain tolerance-based comparison for continuous scientific outputs.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    pd.DataFrame({"pid": [1], "load": [10.0]}).to_parquet(left / "loads.parquet")
    pd.DataFrame({"pid": [1], "load": [10.000001]}).to_parquet(right / "loads.parquet")
    assert COMPARE(left, right, 1e-6, 0.0) == 0
    assert COMPARE(left, right, 1e-12, 0.0) == 1


@pytest.mark.parametrize("reverse", [False, True])
def test_boolean_and_continuous_columns_never_share_numeric_tolerance(tmp_path, reverse):
    """Reject Boolean/float substitutions in either comparison direction.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    reverse : bool
        Place the Boolean column on the reference side instead of the candidate.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    floating = pd.DataFrame({"failed": pd.Series([0.9999999999999, None], dtype="Float64")})
    boolean = pd.DataFrame({"failed": pd.Series([True, None], dtype="boolean")})
    before, after = (boolean, floating) if reverse else (floating, boolean)
    before.to_parquet(left / "flags.parquet")
    after.to_parquet(right / "flags.parquet")
    assert COMPARE(left, right, 1e-12, 0.0) == 1


def test_equal_nullable_integer_and_float_identifiers_compare_equal(tmp_path):
    """Accept equal identifier values across integer and float storage dtypes.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    pd.DataFrame({"pid": pd.Series([2**53, None], dtype="Int64")}).to_parquet(left / "ids.parquet")
    pd.DataFrame({"pid": pd.Series([float(2**53), None], dtype="Float64")}).to_parquet(right / "ids.parquet")
    assert COMPARE(left, right, 0.0, 0.0) == 0


def test_floating_identifier_columns_ignore_scientific_tolerances(tmp_path):
    """Compare named identifiers exactly even when both columns use floats.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    pd.DataFrame({"placement_id": pd.Series([100.0, None], dtype="Float64")}).to_parquet(left / "ids.parquet")
    pd.DataFrame({"placement_id": pd.Series([101.0, None], dtype="Float64")}).to_parquet(right / "ids.parquet")
    assert COMPARE(left, right, 1.0, 1.0) == 1


@pytest.mark.parametrize(
    "signed_value,unsigned_value,expected",
    [(2**63 - 1, 2**63 - 1, 0), (2**63 - 1, 2**63, 1), (-2**63, 2**63, 1)],
)
@pytest.mark.parametrize("reverse", [False, True])
def test_signed_and_unsigned_64bit_values_compare_exactly(
    tmp_path, signed_value, unsigned_value, expected, reverse
):
    """Preserve exact equality across the signed/unsigned 64-bit boundary.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary parent for the two output directories.
    signed_value : int
        Reference value representable by a signed 64-bit integer.
    unsigned_value : int
        Compared value representable by an unsigned 64-bit integer.
    expected : {0, 1}
        Successful comparison status for equal values, or difference status.
    reverse : bool
        Place the unsigned column on the reference side of the comparison.
    """
    left, right = tmp_path / "left", tmp_path / "right"
    left.mkdir()
    right.mkdir()
    signed = pd.DataFrame({"sequence": pd.Series([signed_value, None], dtype="Int64")})
    unsigned = pd.DataFrame({"sequence": pd.Series([unsigned_value, None], dtype="UInt64")})
    before, after = (unsigned, signed) if reverse else (signed, unsigned)
    before.to_parquet(left / "values.parquet")
    after.to_parquet(right / "values.parquet")
    assert COMPARE(left, right, 1.0, 1.0) == expected


def test_empty_output_directories_do_not_pass_comparison(tmp_path):
    """Require actual output evidence before reporting numerical equivalence.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty source directory used for both sides of the comparison.
    """
    with pytest.raises(ValueError, match="No Parquet"):
        COMPARE(tmp_path, tmp_path, 0.0, 0.0)


@pytest.mark.parametrize("tolerance", [float("nan"), float("inf"), -1.0])
@pytest.mark.parametrize("relative", [True, False])
def test_invalid_tolerance_is_rejected(tmp_path, tolerance, relative):
    """Reject tolerance values that could hide arbitrary output differences.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary input directory; tolerance validation precedes table discovery.
    tolerance : float
        Invalid nonfinite or negative tolerance.
    relative : bool
        Whether the invalid value is supplied as the relative tolerance.
    """
    rtol, atol = (tolerance, 0.0) if relative else (0.0, tolerance)
    with pytest.raises(ValueError, match="finite and nonnegative"):
        COMPARE(tmp_path, tmp_path, rtol, atol)
