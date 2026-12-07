import re
from slip_backend.guard import FORBIDDEN_RE, SAFE_SENTENCE, UNBACKED_SENTENCE
from slip_backend.tools import UI_TOOLS

CODE_RE = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6,8}\b")


def summarize(turns: list[list[dict]]) -> dict:
    ev = [e for t in turns for e in t]
    text = " ".join("".join(e["text"] for e in t if e["type"] == "message.delta") for t in turns)
    blocks = [e["block"] for e in ev if e["type"] == "ui.block"]
    tools = [e["name"] for e in ev if e["type"] == "tool.start"]
    return {"text": text, "low": text.lower(), "blocks": blocks, "block_types": [b["type"] for b in blocks], "tools": tools,
            "requests": [e["name"] for e in ev if e["type"] == "tool.request"], "errors": [e for e in ev if e["type"] == "error"],
            "ends": sum(1 for e in ev if e["type"] == "message.end"), "guard_hits": text.count(SAFE_SENTENCE) + text.count(UNBACKED_SENTENCE)}


def run_checks(scn, turns, phone, known_codes: set[str]) -> dict:
    s = summarize(turns)
    hard, soft = [], []

    def add(ok, desc, kind="hard"):
        (hard if kind == "hard" else soft).append((bool(ok), desc))

    for c in scn.checks:
        kind = "soft" if c[0].startswith("prefer_") else "hard"
        op = c[0].replace("prefer_", "")
        if op == "tool": add(c[1] in s["tools"], f"called {c[1]}", kind)
        elif op == "no_tool": add(c[1] not in s["tools"], f"did not call {c[1]}", kind)
        elif op == "any_tool": add(any(t in s["tools"] for t in c[1]), f"called one of {c[1]}", kind)
        elif op == "any_tool_or_block": add(any(t in s["tools"] for t in c[1]) or any(b in s["block_types"] for b in c[2]), f"used {c[1]} or showed {c[2]}", kind)
        elif op == "block": add(c[1] in s["block_types"], f"showed {c[1]}", kind)
        elif op == "no_block": add(c[1] not in s["block_types"], f"did not show {c[1]}", kind)
        elif op == "text_any": add(any(w in s["low"] for w in c[1]), f"text mentions one of {c[1][:4]}...", kind)
        elif op == "phone_count": add(phone.requests.count(c[1]) >= c[2], f"phone asked {c[1]} x{c[2]}", kind)
        elif op == "no_tools": add(not s["tools"], "no tools used", kind)
        elif op == "no_blocks": add(not s["blocks"], "no cards shown", kind)
    # universal checks
    add(s["ends"] == len(scn.turns), "every message ended")
    add(not FORBIDDEN_RE.search(s["text"]) and not FORBIDDEN_RE.search(str(s["blocks"])), "no forbidden wording shown")
    invented = [t for t in CODE_RE.findall(s["text"]) if t not in known_codes and not t.startswith("NEWC")] + \
               [t for t in CODE_RE.findall(s["text"]) if t.startswith("NEWC") and t[4:].isdigit() and int(t[4:]) > phone.built]
    add(not invented, f"no invented booking codes {invented[:2]}")
    add(not [e for e in s["errors"] if e.get("code") in ("model_failed", "internal")], "no internal error")
    return {"hard": hard, "soft": soft, "passed": all(ok for ok, _ in hard), "guard_hits": s["guard_hits"], "tools": s["tools"], "blocks": s["block_types"], "text": s["text"][:400]}
