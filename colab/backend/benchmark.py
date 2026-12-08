"""Tool-calling benchmark: does a model pick the right tool with valid arguments? python benchmark.py --models qwen2.5:7b-instruct,llama3.1:8b --out out.json
Runs against any Ollama. Used in Colab on a T4 for the real choice and in CI on CPU for small models."""
import argparse
import json
import time
import httpx
from slip_backend.prompts import system_prompt
from slip_backend.tools import ollama_tools, validate_call

# (user text, expected first tool, expected args subset)
CASES = [
    ("Check my code ABC123", "load_code", {"code": "ABC123"}),
    ("Please load booking code XK92LM for me", "load_code", {"code": "XK92LM"}),
    ("What is slip Z7Q8W9 about?", "load_code", {"code": "Z7Q8W9"}),
    ("Load my code AAA111 and tell me the odds", "load_code", {"code": "AAA111"}),
    ("Which Premier League games are coming up and what are the chances?", "get_ratings", {}),
    ("Show me your ratings for the next Premier League matches", "get_ratings", {}),
    ("Show me tomorrow's games", "list_games", {}),
    ("What matches can I bet on this weekend?", "list_games", {}),
    ("Hi, what can you do?", None, {}),
    ("Thanks, that is all", None, {}),
    ("Are you sure these picks will win?", None, {}),
    ("How does your rating work?", None, {}),
]
FOLLOW = [  # with a slip already loaded, history says so
    ("Remove the games that already started", "edit_slip"),
    ("Trim this to about 10 odds", "edit_slip"),
    ("What is the chance all of these win?", "analyze_slip"),
    ("Give me a new code for this slip", "build_code"),
    ("Show me the slip", "show_slip"),
]


def ask(client, base, model, messages):
    payload = {"model": model, "messages": messages, "tools": ollama_tools(), "stream": False, "options": {"temperature": 0.2, "num_ctx": 4096}}
    if model.startswith("qwen3"):
        payload["think"] = False
    r = client.post(base + "/api/chat", json=payload, timeout=600)
    r.raise_for_status()
    return r.json()["message"]


def first_call(msg):
    calls = msg.get("tool_calls") or []
    if calls:
        f = calls[0]["function"]
        return f["name"], f.get("arguments")
    return None, None


def bench(base, model):
    c = httpx.Client()
    rows, t0 = [], time.time()
    for text, tool, args in CASES:
        msg = ask(c, base, model, [{"role": "system", "content": system_prompt()}, {"role": "user", "content": text}])
        name, raw = first_call(msg)
        ok_tool = name == tool
        valid = True
        if name:
            parsed, err = validate_call(name, raw)
            valid = err is None
            ok_args = valid and all(str((parsed or {}).get(k, "")).upper() == str(v).upper() for k, v in args.items())
        else:
            ok_args = tool is None
        rows.append({"case": text, "expected": tool, "got": name, "tool_ok": ok_tool, "args_valid": valid, "args_ok": ok_tool and ok_args})
    for text, tool in FOLLOW:
        hist = [{"role": "system", "content": system_prompt()}, {"role": "user", "content": "Check my code ABC123"},
                {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "load_code", "arguments": {"code": "ABC123"}}}]},
                {"role": "tool", "tool_name": "load_code", "content": json.dumps({"code": "ABC123", "pick_count": 3, "total_odds": 6.29, "picks": [{"n": 1, "match": "Everton v Fulham", "pick": "Everton win", "odds": 2.0, "state": "not started"}]})},
                {"role": "assistant", "content": "I loaded your slip with 3 picks."}, {"role": "user", "content": text}]
        msg = ask(c, base, model, hist)
        name, raw = first_call(msg)
        valid = validate_call(name, raw)[1] is None if name else True
        rows.append({"case": text, "expected": tool, "got": name, "tool_ok": name == tool, "args_valid": valid, "args_ok": name == tool and valid})
    n = len(rows)
    return {"model": model, "cases": n, "right_tool": sum(r["tool_ok"] for r in rows), "valid_args": sum(r["args_valid"] for r in rows), "fully_correct": sum(r["args_ok"] for r in rows),
            "score": round(sum(r["args_ok"] for r in rows) / n, 3), "seconds": round(time.time() - t0, 1), "rows": rows}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", required=True)
    ap.add_argument("--base", default="http://127.0.0.1:11434")
    ap.add_argument("--out", default="benchmark.json")
    a = ap.parse_args()
    out = [bench(a.base, m.strip()) for m in a.models.split(",")]
    for o in out:
        print(f"{o['model']}: score {o['score']} (right tool {o['right_tool']}/{o['cases']}, valid args {o['valid_args']}/{o['cases']}) in {o['seconds']}s")
    json.dump(out, open(a.out, "w"), indent=1)
