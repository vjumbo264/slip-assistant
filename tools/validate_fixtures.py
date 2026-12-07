"""Validate docs/fixtures against docs/schemas (Python side of the A2 acceptance check)."""
import json, pathlib, sys
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

root = pathlib.Path(__file__).resolve().parent.parent / "docs"
schemas = {p.name: json.loads(p.read_text()) for p in (root / "schemas").glob("*.schema.json")}
registry = Registry().with_resources([(s["$id"], Resource.from_contents(s)) for s in schemas.values()] + [(n, Resource.from_contents(s)) for n, s in schemas.items()])
manifest = json.loads((root / "fixtures" / "manifest.json").read_text())
failed = 0
for item in manifest:
    data = json.loads((root / "fixtures" / item["file"]).read_text())
    errors = list(Draft202012Validator(schemas[item["schema"]], registry=registry).iter_errors(data))
    ok = (not errors) == item["valid"]
    if not ok:
        failed += 1
        print("FAIL", item["file"], "expected", "valid" if item["valid"] else "invalid", [e.message[:80] for e in errors[:2]])
print(f"{len(manifest) - failed}/{len(manifest)} fixtures behaved as expected")
sys.exit(1 if failed else 0)
