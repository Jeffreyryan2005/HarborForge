import pytest
import click


def _import_unit_types():
    from click.types import DATASIZE, DURATION, DataSizeParamType, DurationParamType

    return DATASIZE, DURATION, DataSizeParamType, DurationParamType


def test_datasize_basic_and_decimal_units():
    DATASIZE, _, DataSizeParamType, _ = _import_unit_types()
    assert isinstance(DATASIZE, DataSizeParamType)
    assert DATASIZE.convert("500", None, None) == 500
    assert DATASIZE.convert("1B", None, None) == 1
    assert DATASIZE.convert("10KB", None, None) == 10000
    assert DATASIZE.convert("2MB", None, None) == 2000000
    assert DATASIZE.convert("1.5GB", None, None) == 1500000000


def test_datasize_binary_units_and_case_insensitivity():
    DATASIZE, _, _, _ = _import_unit_types()
    assert DATASIZE.convert("1KiB", None, None) == 1024
    assert DATASIZE.convert("2kib", None, None) == 2048
    assert DATASIZE.convert("1GiB", None, None) == 1073741824
    assert DATASIZE.convert("512", None, None) == 512


def test_datasize_invalid_inputs_raise_bad_parameter():
    DATASIZE, _, _, _ = _import_unit_types()
    with pytest.raises(click.BadParameter):
        DATASIZE.convert("invalid_size", None, None)
    with pytest.raises(click.BadParameter):
        DATASIZE.convert("10XYZ", None, None)


def test_duration_basic_and_time_units():
    _, DURATION, _, DurationParamType = _import_unit_types()
    assert isinstance(DURATION, DurationParamType)
    assert DURATION.convert("30", None, None) == 30.0
    assert DURATION.convert("45s", None, None) == 45.0
    assert DURATION.convert("2sec", None, None) == 2.0
    assert DURATION.convert("5secs", None, None) == 5.0
    assert DURATION.convert("1m", None, None) == 60.0
    assert DURATION.convert("2min", None, None) == 120.0
    assert DURATION.convert("1h", None, None) == 3600.0
    assert DURATION.convert("1.5hr", None, None) == 5400.0
    assert DURATION.convert("1d", None, None) == 86400.0
    assert DURATION.convert("500ms", None, None) == 0.5


def test_duration_numeric_passthrough_and_case_insensitivity():
    _, DURATION, _, _ = _import_unit_types()
    assert DURATION.convert(123, None, None) == 123
    assert DURATION.convert(45.6, None, None) == 45.6
    assert DURATION.convert("10MIN", None, None) == 600.0
    assert DURATION.convert("5HRS", None, None) == 18000.0


def test_duration_invalid_inputs_raise_bad_parameter():
    _, DURATION, _, _ = _import_unit_types()
    with pytest.raises(click.BadParameter):
        DURATION.convert("not_a_duration", None, None)
    with pytest.raises(click.BadParameter):
        DURATION.convert("10centuries", None, None)
