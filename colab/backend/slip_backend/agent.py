import asyncio
import json
import re
import uuid
from typing import Awaitable, Callable

from jsonschema import Draft202012Validator
from referencing import Registry, Resource
import pathlib

from . import ui
from .cloud import CloudClient, CloudError
from .config import Config
from .guard import StreamGuard, sanitize_text
from .llm import LLMError
from .prompts import system_prompt
from .session import Session
from .tools import DEVICE_TOOLS, LABELS, UI_TOOLS, ollama_tools, validate_call

Emit = Callable[[dict], Awaitable[None]]

CODE_RE = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6,8}\b")
ADD_RE = re.compile(r"\b(add|combine|merge|plus|together)\b", re.I)

_SCHEMA_DIR = pathlib.Path(__file__).with_name("schemas")
_schemas = {p.name: json.loads(p.read_text()) for p in _SCHEMA_DIR.glob("*.schema.json")}
_registry = Registry().with_resources([(n, Resource.from_contents(s)) for n, s in _schemas.items()] + [(s["$id"], Resource.from_contents(s)) for s in _schemas.values()])
_slip_validator = Draft202012Validator(_schemas["slip.schema.json"], registry=_registry)

DEVICE_ERRORS = {
    "invalid_code": "SportyBet does not recognise this code. Ask the user to check it.",
    "expired_code": "This booking code has expired.",
    "empty_slip": "The code has no picks in it.",
    "unreachable": "The phone could not reach SportyBet.",
    "blocked": "SportyBet refused this request from the phone. Nothing else can be done for this step now.",
    "not_available": "This is not available on the phone.",
    "internal": "The phone could not complete this step.",
}


def pct(p: float) -> str:
    return f"{p * 100:.1f}%" if p < 0.1 else f"{round(p * 100)}%"


def fmt_odds(x: float) -> str:
    return f"{x:.2f}"


def summarize_slip(slip: dict, analysis: dict | None = None) -> dict:
    picks = []
    ratings = {}
    if analysis:
        for i, s in enumerate(analysis["selections"]):
            ratings[i] = s.get("prediction")
    for i, s in enumerate(slip["selections"]):
        r = ratings.get(i)
        item = {"n": i + 1, "match": f"{s['homeTeam']} v {s['awayTeam']}", "league": s.get("league", ""), "kickoffWAT": s.get("kickoffWat"),
                "pick": s.get("label") or s.get("pick"), "odds": s["odds"], "state": ui.pick_state(s).replace("_", " ")}
        if analysis:
            item["our_chance"] = pct(r["probability"]) if r and r.get("status") == "rated" else "no rating"
        picks.append(item)
    return {"code": slip.get("code"), "pick_count": len(picks), "total_odds": slip["totalOdds"], "picks": picks}


def extract_inline_calls(text: str) -> list[dict]:
    """Some models print the call as JSON text. Accept {"name":..., "arguments":{...}} objects or lists of them."""
    t = text.strip()
    t = re.sub(r"^<tool_call>\s*|\s*</tool_call>$", "", t)
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    if not t or t[0] not in "{[":
        return []
    try:
        obj = json.loads(t)
    except json.JSONDecodeError:
        return []
    objs = obj if isinstance(obj, list) else [obj]
    calls = []
    for o in objs:
        if isinstance(o, dict) and isinstance(o.get("name"), str) and ("arguments" in o or "parameters" in o):
            calls.append({"function": {"name": o["name"], "arguments": o.get("arguments", o.get("parameters"))}})
    return calls


class Agent:
    def __init__(self, cfg: Config, llm, cloud: CloudClient):
        self.cfg, self.llm, self.cloud = cfg, llm, cloud

    # ---- device relay -------------------------------------------------
    async def device_call(self, s: Session, name: str, args: dict) -> dict:
        rid = uuid.uuid4().hex[:12]
        fut = asyncio.get_running_loop().create_future()
        s.pending[rid] = fut
        try:
            await s.emit({"type": "tool.request", "request_id": rid, "name": name, "args": args, "timeout_s": self.cfg.device_timeout_s})
            return await asyncio.wait_for(fut, self.cfg.device_timeout_s + 2)
        except asyncio.TimeoutError:
            return {"ok": False, "error": {"code": "unreachable", "message": "The phone did not answer in time."}}
        finally:
            s.pending.pop(rid, None)

    # ---- tools --------------------------------------------------------
    async def run_tool(self, s: Session, name: str, a: dict) -> str:
        try:
            out = await getattr(self, "t_" + name)(s, a)
        except CloudError as e:
            out = {"error": e.message}
        except Exception as e:  # never let a tool crash the loop
            out = {"error": f"Step failed ({type(e).__name__})."}
        text = json.dumps(out, ensure_ascii=False)
        s.ledger.add_text(text)
        return text

    def need_slip(self, s: Session, part: int | None = None) -> dict | None:
        if part is not None:
            parts = getattr(s, "parts", None)
            if parts and 1 <= part <= len(parts):
                return parts[part - 1]
            return None
        return s.working_slip

    async def t_load_code(self, s: Session, a: dict) -> dict:
        done = getattr(s, "turn_loaded", None) or {}
        prior = done.get(a["code"].strip())
        if prior is True and s.working_slip:
            out = summarize_slip(s.working_slip)
            out["note"] = "This code is already loaded. Do not load it again."
            return out
        if isinstance(prior, dict):  # already tried this turn and failed: do not hit SportyBet again
            return {**prior, "note": "Already tried just now. Tell the user what went wrong."}
        res = await self.device_call(s, "load_code", {"code": a["code"].strip()})
        if not res.get("ok"):
            e = res.get("error") or {}
            return {"error": DEVICE_ERRORS.get(e.get("code"), "The phone could not load the code."), "code": e.get("code")}
        slip = res.get("result")
        if not isinstance(slip, dict) or list(_slip_validator.iter_errors(slip)):
            return {"error": "The phone returned the slip in an unexpected shape."}
        if not slip["selections"]:
            return {"error": DEVICE_ERRORS["empty_slip"], "code": "empty_slip"}
        s.parts = None
        if a.get("add") and s.working_slip:
            before = s.working_slip
            res = await self.cloud.edit(before["selections"], [{"op": "combine", "slips": [{"selections": slip["selections"]}]}])
            merged = res["slip"]
            s.set_slip(merged, remember_before=True)
            await s.emit({"type": "slip.state", "slip": merged})
            out = summarize_slip(merged)
            out["note"] = f"Combined with the earlier slip. {res['report'][0].get('discarded', 0)} picks were dropped as duplicates or already started."
            return out
        s.set_slip(slip)
        await s.emit({"type": "slip.state", "slip": slip})
        return summarize_slip(slip)

    async def t_edit_slip(self, s: Session, a: dict) -> dict:
        if not s.working_slip:
            return {"error": "There is no slip yet. Load a booking code first."}
        before = s.working_slip
        res = await self.cloud.edit(before["selections"], a["operations"])
        if res.get("slips"):
            s.before_slip = before
            s.parts = res["slips"]
            return {"split_into": len(s.parts), "parts": [summarize_slip(p) for p in s.parts],
                    "note": "Use the part number with build_code or show_slip."}
        new = res["slip"]
        s.parts = None
        s.set_slip(new, remember_before=True)
        await s.emit({"type": "slip.state", "slip": new})
        removed = [r for rep in res.get("report", []) for r in rep.get("removed", [])]
        info = {"removed": [f"{r['homeTeam']} v {r['awayTeam']} ({r['pick']}, odds {r['odds']})" for r in removed], "removed_count": len(removed),
                "now": summarize_slip(new), "report": [{k: v for k, v in r.items() if k in ("op", "targetReached", "totalOdds", "discarded")} for r in res.get("report", [])]}
        if not new["selections"]:
            info["warning"] = "The slip is now empty."
        return info

    async def ensure_analysis(self, s: Session, slip: dict | None = None) -> dict:
        slip = slip or s.working_slip
        sig = s.slip_signature() if slip is s.working_slip else None
        if sig and s.analysis and s.analysis_for == sig:
            return s.analysis
        res = await self.cloud.analyze(slip["selections"])
        if slip is s.working_slip:
            s.analysis, s.analysis_for = res, sig
        return res

    async def t_analyze_slip(self, s: Session, a: dict) -> dict:
        if not s.working_slip:
            return {"error": "There is no slip yet. Load a booking code first."}
        res = await self.ensure_analysis(s)
        chance = res.get("approximateAllRatedWinProbability")
        out = summarize_slip(s.working_slip, res)
        out.update({"rated_picks": res["ratedCount"], "not_rated_picks": res["unratedCount"],
                    "chance_all_rated_picks_win": pct(chance) if chance is not None else "not available",
                    "scope": "rated picks only" if res["unratedCount"] else "all picks",
                    "warnings": res.get("warnings", [])[:3]})
        return out

    async def t_get_ratings(self, s: Session, a: dict) -> dict:
        res = await self.cloud.predictions()
        s.ratings = res
        items = [f"{p['homeTeam']} v {p['awayTeam']}: home {pct(p['pHome'])}, draw {pct(p['pDraw'])}, away {pct(p['pAway'])} (our top pick: {p['topPick']})"
                 for p in res["predictions"][:15]]
        return {"count": len(res["predictions"]), "matches": items, "note": res.get("note", "")} if items else {"count": 0, "note": "No upcoming Premier League ratings right now."}

    async def t_list_games(self, s: Session, a: dict) -> dict:
        res = await self.device_call(s, "list_games", a)
        if not res.get("ok"):
            e = res.get("error") or {}
            return {"error": DEVICE_ERRORS.get(e.get("code"), "Games could not be listed."), "code": e.get("code"),
                    "hint": "Say you cannot browse games. You can work on codes the user gives you and on Premier League ratings."}
        s.games = res.get("result") or {}
        gs = s.games.get("games", [])[:15]
        return {"count": len(gs), "games": [f"{g['homeTeam']} v {g['awayTeam']} ({g.get('league','')}, {g.get('kickoffWat')})" for g in gs]}

    async def t_build_code(self, s: Session, a: dict) -> dict:
        slip = self.need_slip(s, a.get("part"))
        if not slip or not slip["selections"]:
            return {"error": "There is no slip to build from."}
        keys = [{k: x.get(k, "") for k in ("eventId", "marketId", "specifier", "outcomeId")} for x in slip["selections"]]
        res = await self.device_call(s, "build_code", {"selections": keys})
        if not res.get("ok"):
            e = res.get("error") or {}
            return {"error": DEVICE_ERRORS.get(e.get("code"), "The code could not be built."), "code": e.get("code")}
        r = res.get("result") or {}
        if not isinstance(r.get("code"), str) or not r["code"]:
            return {"error": "SportyBet did not return a code."}
        rejected = r.get("rejected") or []
        s.last_code = {"code": r["code"], "shareUrl": r.get("shareUrl"), "expires": r.get("expires"), "totalOdds": slip["totalOdds"], "pickCount": len(slip["selections"]) - len(rejected)}
        out = {"code": r["code"], "expires": r.get("expires"), "pick_count": s.last_code["pickCount"], "total_odds": slip["totalOdds"]}
        if rejected:
            out["not_included"] = len(rejected)
            out["warning"] = "Some picks could not be put in the new code. Tell the user."
        return out

    # ---- UI tools (numbers come from state, never from the model) ------
    async def t_show_slip(self, s: Session, a: dict) -> dict:
        slip = self.need_slip(s, a.get("part"))
        if not slip:
            return {"error": "There is no slip to show."}
        analysis = await self.ensure_analysis(s, slip)
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": ui.slip_card(s, analysis if slip is s.working_slip else {**analysis})})
        chance = analysis.get("approximateAllRatedWinProbability")
        return {"shown": True, "total_odds": slip["totalOdds"], "chance_all_rated_picks_win": pct(chance) if chance is not None else "not available"}

    async def t_show_code(self, s: Session, a: dict) -> dict:
        if not s.last_code:
            return {"error": "No code has been built yet."}
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": ui.code_card(s.last_code)})
        return {"shown": True}

    async def t_show_matches(self, s: Session, a: dict) -> dict:
        if a["source"] == "ratings":
            if not s.ratings:
                s.ratings = await self.cloud.predictions()
            if not s.ratings["predictions"]:
                return {"error": "There are no upcoming Premier League ratings right now."}
            block = ui.matches_from_ratings(s.ratings)
        else:
            if not s.games:
                return {"error": "No games list is available. Say you cannot browse games."}
            block = ui.matches_from_games(s.games)
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": block})
        return {"shown": True, "matches": len(block["matches"])}

    async def t_show_compare(self, s: Session, a: dict) -> dict:
        if not (s.before_slip and s.working_slip):
            return {"error": "There is no earlier version to compare with."}
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": ui.compare(s.before_slip, s.working_slip)})
        return {"shown": True}

    async def t_show_choices(self, s: Session, a: dict) -> dict:
        opts = [sanitize_text(o) for o in a["options"]]
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": ui.choices(opts)})
        return {"shown": True}

    async def t_show_warning(self, s: Session, a: dict) -> dict:
        await s.emit({"type": "ui.block", "id": uuid.uuid4().hex[:8], "block": ui.warning(sanitize_text(a["text"], s.ledger))})
        return {"shown": True}

    # ---- loop ---------------------------------------------------------
    async def run_turn(self, s: Session, text: str, history: list[dict], msg_id: str) -> None:
        s.ledger.add_text(text)
        messages: list[dict] = [{"role": "system", "content": system_prompt()}]
        for h in history[-20:]:
            if h.get("role") in ("user", "assistant") and isinstance(h.get("text"), str) and h["text"].strip():
                messages.append({"role": h["role"], "content": h["text"][: self.cfg.max_text]})
                s.ledger.add_text(h["text"]) if h["role"] == "user" else None
        messages.append({"role": "user", "content": text})
        tools = ollama_tools()
        guard = StreamGuard(s.ledger)
        invalid, seen, spoke = 0, {}, False
        used: list[str] = []
        s.turn_loaded = {}

        async def say(chunks: list[str]) -> None:
            nonlocal spoke
            for c in chunks:
                if c:
                    spoke = True
                    await s.emit({"type": "message.delta", "id": msg_id, "text": c})

        try:
            if self.cfg.preload_codes:
                await self._preload(s, text, messages, used)
            for step in range(self.cfg.max_steps):
                content, calls, hold = "", [], None
                async for item in self.llm.chat_stream(messages, tools):
                    if "content" in item:
                        content += item["content"]
                        if hold is None:
                            hold = content.lstrip()[:1] in ("{", "[", "<", "`") if content.strip() else None
                        if hold is False:
                            await say(guard.feed(item["content"]))
                    if "tool_calls" in item:
                        calls.extend(item["tool_calls"])
                if not calls:
                    calls = extract_inline_calls(content)
                    if calls:
                        content = ""
                if hold and not calls and content:
                    await say(guard.feed(content))
                await say(guard.flush())
                if not calls:
                    break
                messages.append({"role": "assistant", "content": content, "tool_calls": calls})
                for call in calls:
                    fn = call.get("function", {})
                    name, raw = fn.get("name", ""), fn.get("arguments")
                    args, err = validate_call(name, raw)
                    if err:
                        invalid += 1
                        messages.append({"role": "tool", "tool_name": name, "content": json.dumps({"error": err})})
                        if invalid > self.cfg.invalid_call_retries:
                            await say([" I could not complete one of the steps, so I stopped there."])
                            await self._finish(s, msg_id)
                            return
                        continue
                    key = name + json.dumps(args, sort_keys=True)
                    seen[key] = seen.get(key, 0) + 1
                    if seen[key] > 2:
                        messages.append({"role": "tool", "tool_name": name, "content": json.dumps({"error": "You already did this. Answer the user now."})})
                        continue
                    tid = "t" + uuid.uuid4().hex[:8]
                    show_chip = name not in UI_TOOLS
                    if show_chip:
                        await s.emit({"type": "tool.start", "id": tid, "name": name, "label": LABELS[name]})
                    result = await self.run_tool(s, name, args)
                    ok = '"error"' not in result[:12]
                    if ok:
                        used.append(name)
                    if show_chip:
                        await s.emit({"type": "tool.end", "id": tid, "name": name, "ok": ok})
                    messages.append({"role": "tool", "tool_name": name, "content": result})
            else:
                await say([" I ran out of steps before finishing. Tell me what to do next and I will carry on."])
        except LLMError as e:
            await s.emit({"type": "error", "code": "model_failed", "message": "The AI had a problem and could not finish. Please try again."})
        except asyncio.CancelledError:
            raise
        if self.cfg.auto_cards:
            try:
                await self._auto_cards(s, used, spoke, say)
            except Exception:
                pass  # cards are a convenience; never break the reply
        await self._finish(s, msg_id)

    async def _preload(self, s: Session, text: str, messages: list[dict], used: list[str]) -> None:
        """If the user typed a booking code, load it right away (the phone does the request). The model then
        starts from the loaded slip instead of having to remember to call load_code."""
        codes = list(dict.fromkeys(CODE_RE.findall(text)))[:2]
        for i, code in enumerate(codes):
            args = {"code": code}
            if s.working_slip and ADD_RE.search(text) and code != (s.working_slip.get("code") or ""):
                args["add"] = True
            elif s.working_slip and code == (s.working_slip.get("code") or "") and not ADD_RE.search(text):
                s.turn_loaded[code] = True  # same code as the slip already in hand
                continue
            tid = "t" + uuid.uuid4().hex[:8]
            await s.emit({"type": "tool.start", "id": tid, "name": "load_code", "label": LABELS["load_code"]})
            result = await self.run_tool(s, "load_code", args)
            ok = '"error"' not in result[:12]
            await s.emit({"type": "tool.end", "id": tid, "name": "load_code", "ok": ok})
            if ok:
                used.append("load_code")
                s.turn_loaded[code] = True
            else:
                try:
                    s.turn_loaded[code] = json.loads(result)
                except ValueError:
                    s.turn_loaded[code] = {"error": "The code could not be loaded."}
            messages.append({"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "load_code", "arguments": args}}]})
            messages.append({"role": "tool", "tool_name": "load_code", "content": result})

    async def _auto_cards(self, s: Session, used: list[str], spoke: bool, say) -> None:
        """Show the cards the work calls for if the model forgot. Numbers come from state, never from the model."""
        names = set(used)
        shown_ui = names & {"show_slip", "show_code", "show_matches", "show_compare"}
        changed = names & {"load_code", "edit_slip", "build_code"}
        if not changed:
            return
        added = False
        if "edit_slip" in names and "show_compare" not in names and not s.parts and s.before_slip and s.working_slip:
            if '"error"' not in (await self.run_tool(s, "show_compare", {}))[:12]:
                added = True
        if "build_code" in names and "show_code" not in names and s.last_code:
            if '"error"' not in (await self.run_tool(s, "show_code", {}))[:12]:
                added = True
        if "show_slip" not in names and "show_code" not in names and "build_code" not in names and s.working_slip and not (shown_ui - {"show_compare"}):
            if '"error"' not in (await self.run_tool(s, "show_slip", {}))[:12]:
                added = True
        if added and not spoke:
            await say(["Here is the result. The cards show the details."])

    async def _finish(self, s: Session, msg_id: str) -> None:
        await s.emit({"type": "message.end", "id": msg_id})
