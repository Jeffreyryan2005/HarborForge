import pytest
import warnings
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    from click.parser import OptionParser
from click.exceptions import BadOptionUsage, NoSuchOption


def test_add_alias_empty_raises_value_error():
    parser = OptionParser()
    parser.add_option(None, ["--color"], "color")
    with pytest.raises(ValueError):
        parser.add_alias("", "--color")


def test_add_alias_unknown_canonical_raises_value_error():
    parser = OptionParser()
    with pytest.raises(ValueError):
        parser.add_alias("--col", "--unknown")


def test_normalize_alias_exact_match():
    parser = OptionParser()
    parser.add_option(None, ["--color"], "color")
    parser.add_alias("--colour", "--color")
    assert parser._normalize_alias("--colour") == "--color"


def test_normalize_alias_unique_prefix():
    parser = OptionParser()
    parser.add_option(None, ["--color"], "color")
    parser.add_alias("--colour", "--color")
    assert parser._normalize_alias("--col") == "--color"


def test_normalize_alias_ambiguous_prefix_raises_bad_option_usage():
    parser = OptionParser()
    parser.add_option(None, ["--color"], "color")
    parser.add_option(None, ["--column"], "column")
    parser.add_alias("--colour", "--color")
    parser.add_alias("--column-name", "--column")
    with pytest.raises(BadOptionUsage):
        parser._normalize_alias("--col")


def test_parser_parses_alias_successfully():
    parser = OptionParser()
    parser.add_option(None, ["--color"], "color", nargs=1)
    parser.add_alias("--colour", "--color")
    options, args, argv = parser.parse_args(["--colour", "blue"])
    assert options == {"color": "blue"}
