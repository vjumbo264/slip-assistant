"""The eval harness itself: scripted LLM that behaves ideally must pass every scenario that a correct agent can pass."""
import asyncio
import json
import threading
import time
import socket
import pytest
import uvicorn
from conftest import FakeLLM, call
from evals import run_eval
from evals.checks import run_checks
from evals.phone import Phone, build_slips
from evals.scenarios import SCENARIOS, Scenario
from slip_backend.app import create_app
from slip_backend.config import Config
from slip_backend.session import Session
from slip_backend.setup_state import SetupState, STEPS
from conftest import FakeCloud


def test_slips_have_expected_shapes():
    s = build_slips(None)
    assert len(s["LONG001"]["selections"]) >= 12 and len(s["EMPTY01"]["selections"]) if "EMPTY01" in s else True
    assert {x["eventStatus"] for x in s["MIXED01"]["selections"]} == {"not_started", "ended", "live"}
    assert len(SCENARIOS) >= 20 and len({x.id for x in SCENARIOS}) == len(SCENARIOS)


def test_phone_errors():
    p = Phone(build_slips(None))
    assert p.handle("load_code", {"code": "expired1"})["error"]["code"] == "expired_code"
    assert p.handle("load_code", {"code": "nope"})["error"]["code"] == "invalid_code"
    assert p.handle("load_code", {"code": "mixed01"})["ok"] is True
    assert p.handle("build_code", {})["result"]["code"] == "NEWC001"
    assert p.handle("list_games", {})["error"]["code"] == "not_available"
    assert Phone({}, silent=True).handle("load_code", {"code": "x"}) is None


def test_checks_catch_forbidden_and_invented_codes():
    scn = Scenario("t", "t", ["x"], [("no_tools",)])
    turns = [[{"type": "message.delta", "id": "1", "text": "Use code QWERTY99 it is a sure bet"}, {"type": "message.end", "id": "1"}]]
    r = run_checks(scn, turns, Phone({}), set())
    failed = [d for ok, d in r["hard"] if not ok]
    assert any("forbidden" in d for d in failed) and any("invented" in d for d in failed)


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_runner_against_scripted_backend(tmp_path):
    script = [[call("load_code", code="MIXED01")], [call("show_slip")], [{"content": "Done."}]]
    cfg = Config()
    setup = SetupState(model="t")
    for i, _ in STEPS:
        setup.set(i, "done")
    session = Session()
    app = create_app(cfg, FakeLLM(script), FakeCloud(), setup, lambda: "x", session)
    port = free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    th = threading.Thread(target=server.run, daemon=True); th.start()
    for _ in range(50):
        if server.started: break
        time.sleep(0.1)
    scn = next(s for s in SCENARIOS if s.id == "check_code")
    slips = build_slips(None)
    turns, phone = asyncio.run(run_eval.run_scenario(f"ws://127.0.0.1:{port}/ws", session.token, scn, slips, 0, attempt_timeout=20))
    res = run_checks(scn, turns, phone, set(slips))
    server.should_exit = True
    assert res["passed"], res["hard"]
