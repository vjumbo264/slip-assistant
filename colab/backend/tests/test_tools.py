from slip_backend.tools import validate_call, ollama_tools, TOOLS


def test_twelve_small_tools():
    assert len(TOOLS) == 12 and len(ollama_tools()) == 12
    assert all(len(t["description"]) < 160 for t in TOOLS.values())


def test_validation():
    assert validate_call("load_code", {"code": "ABC123"}) == ({"code": "ABC123"}, None)
    assert validate_call("load_code", '{"code": "ABC123"}')[0] == {"code": "ABC123"}
    assert validate_call("load_code", {})[1].startswith("Invalid")
    assert "Unknown tool" in validate_call("hack", {})[1]
    assert validate_call("load_code", {"code": "X", "extra": 1})[1]
    assert validate_call("load_code", "not json")[1]
    assert validate_call("show_choices", {"options": []})[1]
    assert validate_call("edit_slip", {"operations": [{"op": "explode"}]})[1]
    assert validate_call("build_code", None) == ({}, None)
