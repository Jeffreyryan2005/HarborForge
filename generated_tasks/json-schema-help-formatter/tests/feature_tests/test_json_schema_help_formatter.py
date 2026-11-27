import json
import pytest
from click.formatting import HelpFormatter

def test_write_json_schema_basic():
    f = HelpFormatter()
    data = {"usage": "test", "description": "desc", "parameters": []}
    f.write_json_schema(data)
    output = json.loads(f.getvalue())
    assert output == data

def test_write_json_schema_nested_commands():
    f = HelpFormatter()
    data = {
        "usage": "main",
        "commands": {
            "sub": {"usage": "sub", "description": "sub-desc", "parameters": []}
        }
    }
    f.write_json_schema(data)
    output = json.loads(f.getvalue())
    assert output["commands"]["sub"]["usage"] == "sub"

def test_write_json_schema_non_serializable_types():
    f = HelpFormatter()
    # Callable and custom object should be converted to string
    data = {"usage": lambda x: x, "val": object()}
    f.write_json_schema(data)
    output = json.loads(f.getvalue())
    assert "<lambda>" in output["usage"]
    assert "object object" in output["val"]

def test_write_json_schema_invalid_input_raises_error():
    f = HelpFormatter()
    # Circular reference should trigger TypeError
    data = {}
    data["self"] = data
    with pytest.raises(TypeError):
        f.write_json_schema(data)

def test_write_json_schema_preserves_existing_buffer():
    f = HelpFormatter()
    f.write_text("Existing text")
    data = {"usage": "json"}
    f.write_json_schema(data)
    # The buffer should contain both text and json
    assert "Existing text" in f.getvalue()
    assert '{"usage": "json"}' in f.getvalue()

def test_write_json_schema_parameter_structure():
    f = HelpFormatter()
    data = {
        "parameters": [
            {"name": "--opt", "type": "str", "help": "help text"}
        ]
    }
    f.write_json_schema(data)
    output = json.loads(f.getvalue())
    assert output["parameters"][0]["name"] == "--opt"
    assert output["parameters"][0]["help"] == "help text"
