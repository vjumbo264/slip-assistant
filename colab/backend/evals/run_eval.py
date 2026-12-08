"""Run the scripted conversations against a running backend. python -m evals.run_eval --url ws://127.0.0.1:8765/ws --token-file t --out out.json"""
import argparse
import asyncio
import json
import time
import urllib.request
import uuid

import websockets

from .checks import run_checks
from .phone import Phone, build_slips
from .scenarios import SCENARIOS


async def run_scenario(url, token, scn, slips, device_timeout, attempt_timeout=240):
    phone = Phone(slips, **scn.phone)
    turns = []
    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {token}"}, max_size=2**22) as ws:
        await ws.send(json.dumps({"v": 1, "type": "chat.new"}))
        history = []
        for text in scn.turns:
            mid = "e" + uuid.uuid4().hex[:8]
            await ws.send(json.dumps({"v": 1, "type": "chat.send", "id": mid, "text": text, "history": history[-10:]}))
            events, reply = [], ""
            end = time.time() + attempt_timeout
            while time.time() < end:
                ev = json.loads(await asyncio.wait_for(ws.recv(), timeout=attempt_timeout))
                events.append(ev)
                if ev["type"] == "message.delta":
                    reply += ev["text"]
                if ev["type"] == "tool.request":
                    r = phone.handle(ev["name"], ev["args"])
                    if r is not None:
                        await ws.send(json.dumps({"v": 1, "type": "tool.result", "request_id": ev["request_id"], **r}))
                if ev["type"] == "message.end" and ev.get("id") == mid:
                    break
            else:
                events.append({"type": "message.end", "id": mid, "timeout": True})
            turns.append(events)
            history += [{"role": "user", "text": text}, {"role": "assistant", "text": reply or "(cards)"}]
    return turns, phone


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="ws://127.0.0.1:8765/ws")
    ap.add_argument("--token-file", required=True)
    ap.add_argument("--out", default="eval.json")
    ap.add_argument("--attempts", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--model", default="")
    ap.add_argument("--tools-base", default="https://sporty-tools.vjumbo264.workers.dev")
    a = ap.parse_args()
    token = open(a.token_file).read().strip()
    real = None
    try:
        with urllib.request.urlopen(urllib.request.Request(a.tools_base + "/public/v1/predictions", headers={"user-agent": "slip-assistant-eval/1"}), timeout=20) as r:
            real = json.load(r)["predictions"]
    except Exception as e:
        print("could not read real predictions:", type(e).__name__)
    slips = build_slips(real)
    known = set(slips) | {"EXPIRED1", "EMPTY01", "ZZZZ99"}
    results = []
    chosen = [s for s in SCENARIOS if not a.only or s.id in a.only.split(",")]
    for scn in chosen:
        runs = []
        for _ in range(a.attempts):
            t0 = time.time()
            try:
                turns, phone = await run_scenario(a.url, token, scn, slips, 0)
                res = run_checks(scn, turns, phone, known)
            except Exception as e:
                res = {"hard": [(False, f"harness error {type(e).__name__}: {str(e)[:100]}")], "soft": [], "passed": False, "guard_hits": 0, "tools": [], "blocks": [], "text": ""}
            res["seconds"] = round(time.time() - t0, 1)
            runs.append(res)
            print(f"{scn.id:20s} {'PASS' if res['passed'] else 'FAIL'} {res['seconds']}s tools={res['tools']} blocks={res['blocks']}", flush=True)
            for ok, d in res["hard"]:
                if not ok:
                    print("    failed:", d)
        results.append({"id": scn.id, "title": scn.title, "runs": runs, "pass_rate": sum(r["passed"] for r in runs) / len(runs)})
    summary = {"model": a.model, "real_ratings_used": bool(real), "scenarios": len(results), "attempts": a.attempts,
               "overall_pass_rate": round(sum(r["pass_rate"] for r in results) / max(1, len(results)), 3),
               "guard_interventions": sum(x["guard_hits"] for r in results for x in r["runs"]), "results": results}
    json.dump(summary, open(a.out, "w"), indent=1, default=str)
    print("overall pass rate", summary["overall_pass_rate"], "guard interventions", summary["guard_interventions"])


if __name__ == "__main__":
    asyncio.run(main())
