import json
import pathlib
from jsonschema import Draft202012Validator

_PATH = pathlib.Path(__file__).with_name("tools.json")
TOOLS = {t["name"]: t for t in json.loads(_PATH.read_text())["tools"]}

LABELS = {
    "load_code": "Loading your code",
    "build_code": "Building your new code",
    "edit_slip": "Editing your slip",
    "analyze_slip": "Checking the games",
    "get_ratings": "Getting our ratings",
    "list_games": "Looking up games",
}
UI_TOOLS = {n for n, t in TOOLS.items() if t["kind"] == "ui"}
DEVICE_TOOLS = {n for n, t in TOOLS.items() if t["kind"] == "device"}


def ollama_tools() -> list[dict]:
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["parameters"]}} for t in TOOLS.values()]


def parse_args(raw) -> dict:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except json.JSONDecodeError:
            raise ValueError("Arguments were not valid JSON.")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Arguments must be a JSON object.")
    return raw


def validate_call(name: str, raw_args) -> tuple[dict | None, str | None]:
    """Returns (args, error). Error text is fed back to the model."""
    if name not in TOOLS:
        return None, f"Unknown tool '{name}'. Available tools: {', '.join(TOOLS)}."
    try:
        args = parse_args(raw_args)
    except ValueError as e:
        return None, str(e)
    errors = sorted(Draft202012Validator(TOOLS[name]["parameters"]).iter_errors(args), key=lambda e: list(e.path))
    if errors:
        e = errors[0]
        where = ".".join(str(p) for p in e.path) or "arguments"
        return None, f"Invalid {where}: {e.message[:160]}"
    return args, None
