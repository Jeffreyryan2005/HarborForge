import pytest
import click
from click.exceptions import ClickException, BadParameter, MissingParameter, NoSuchOption

def test_base_exception_to_dict():
    e = ClickException("generic error")
    data = e.to_dict()
    assert data["code"] is None
    assert data["message"] == "generic error"
    assert data["params"] == []

def test_bad_parameter_to_dict():
    # Use a dummy parameter object to satisfy the param requirement
    param = click.Option(["--foo"])
    e = BadParameter("invalid", param=param)
    data = e.to_dict()
    assert data["code"] == "bad_parameter"
    assert data["params"] == ["foo"]

def test_missing_parameter_to_dict():
    param = click.Option(["--bar"])
    e = MissingParameter("missing", param=param)
    data = e.to_dict()
    assert data["code"] == "missing_parameter"
    assert data["params"] == ["bar"]

def test_no_such_option_to_dict():
    e = NoSuchOption("--unknown")
    data = e.to_dict()
    assert data["code"] == "no_such_option"
    assert data["params"] == []

def test_exception_hierarchy_codes():
    # Verify specific subclasses have expected codes
    assert BadParameter("x").error_code == "bad_parameter"
    assert MissingParameter("x").error_code == "missing_parameter"
    assert NoSuchOption("x").error_code == "no_such_option"

def test_to_dict_handles_none_params():
    # Ensure robustness when param is None
    e = BadParameter("msg", param=None)
    data = e.to_dict()
    assert data["params"] == []
