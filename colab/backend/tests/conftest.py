import json
import pathlib
import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from slip_backend.app import create_app
from slip_backend.config import Config
from slip_backend.session import Session
from slip_backend.setup_state import SetupState, STEPS

ROOT = pathlib.Path(__file__).resolve().parents[3]
FIX = ROOT / "docs" / "fixtures" / "valid"
SLIP = json.loads((FIX / "slip.json").read_text())

_schemas = {p.name: json.loads(p.read_text()) for p in (ROOT / "docs" / "schemas").glob("*.schema.json")}
_reg = Registry().with_resources([(n, Resource.from_contents(s)) for n, s in _schemas.items()] + [(s["$id"], Resource.from_contents(s)) for s in _schemas.values()])
EVENT_V = Draft202012Validator(_schemas["backend-to-app.schema.json"], registry=_reg)


def started(sel):
    return sel["eventStatus"] in ("live", "ended")


class FakeLLM:
    """Plays a script: a list of steps; each step is a list of {'content': str} / {'tool_calls': [...]} items."""

    def __init__(self, script):
        self.script, self.calls = list(script), []

    async def chat_stream(self, messages, tools):
        self.calls.append(json.loads(json.dumps(messages)))
        step = self.script.pop(0) if self.script else [{"content": "Done."}]
        for item in step:
            yield item

    async def ready(self):
        return True


def call(name, **args):
    return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}


class FakeCloud:
    def __init__(self):
        self.edits, self.analyses = [], 0

    async def analyze(self, selections):
        self.analyses += 1
        rated = [s["prediction"]["probability"] for s in selections if s.get("prediction", {}).get("status") == "rated"]
        prod = 1.0
        for p in rated:
            prod *= p
        tot = 1.0
        for s in selections:
            tot *= s["odds"]
        return {"selections": selections, "totalOdds": round(tot, 2), "ratedCount": len(rated), "unratedCount": len(selections) - len(rated),
                "approximateAllRatedWinProbability": prod if rated else None, "warnings": ["Model estimate, not a betting edge or advice."]}

    async def edit(self, selections, operations):
        sels = list(selections)
        report = []
        for op in operations:
            removed = []
            if op["op"] == "remove" and op.get("filter", {}).get("status") == "started":
                removed = [s for s in sels if started(s)]
                sels = [s for s in sels if not started(s)]
            if op["op"] == "combine":
                seen = {(x["eventId"], x["marketId"], x.get("specifier", ""), x["outcomeId"]) for x in sels}
                extra = [x for sl in op["slips"] for x in sl["selections"] if (x["eventId"], x["marketId"], x.get("specifier", ""), x["outcomeId"]) not in seen and not started(x)]
                sels += extra
            report.append({"op": op["op"], "removed": removed, "discarded": 0})
        tot = 1.0
        for s in sels:
            tot *= s["odds"]
        return {"slip": {"code": None, "status": "unsaved", "selections": sels, "totalOdds": round(tot, 2) if sels else 0}, "report": report}

    async def predictions(self):
        return {"predictions": [{"fixtureId": "m1", "league": "Premier League", "homeTeam": "Everton", "awayTeam": "Fulham", "kickoffMs": 1796565600000,
                                 "kickoffUtc": "2026-12-06T14:00:00.000Z", "pHome": 0.42, "pDraw": 0.28, "pAway": 0.30, "topPick": "Home"}], "note": "n"}

    async def aclose(self):
        pass


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    from slip_backend import ui
    monkeypatch.setattr(ui, "_now", lambda: 1796558400000)  # 2026-12-06T12:00Z, before the fixture kickoffs


@pytest.fixture
def make():
    def _make(script, cfg=None, cloud=None, ready=True, release=None, **kw):
        cfg = cfg or Config(preload_codes=False, auto_cards=False)
        setup = SetupState(model="test")
        if ready:
            for i, _ in STEPS:
                setup.set(i, "done")
        session = Session()
        released = []
        app = create_app(cfg, FakeLLM(script), cloud or FakeCloud(), setup, release or (lambda: released.append(1) or "released"), session, **kw)
        app.state.released_calls = released
        client = TestClient(app)
        return client, app, session
    return _make


def hdr(session):
    return {"Authorization": f"Bearer {session.token}"}


def send(ws, **m):
    ws.send_text(json.dumps({"v": 1, **m}))


def converse(ws, text, phone=None, mid="m1", **extra):
    """Send chat.send, answer tool.request via phone(name,args)->tool.result fields, return all events until message.end."""
    send(ws, type="chat.send", id=mid, text=text, **extra)
    events = []
    while True:
        ev = json.loads(ws.receive_text())
        errs = list(EVENT_V.iter_errors(ev))
        assert not errs, (ev, errs[0].message)
        events.append(ev)
        if ev["type"] == "tool.request":
            reply = phone(ev["name"], ev["args"]) if phone else {"ok": False, "error": {"code": "not_available", "message": "n"}}
            if reply is not None:
                send(ws, type="tool.result", request_id=ev["request_id"], **reply)
        if ev["type"] == "message.end":
            return events


def types(events):
    return [e["type"] for e in events]


def text_of(events):
    return "".join(e["text"] for e in events if e["type"] == "message.delta")
