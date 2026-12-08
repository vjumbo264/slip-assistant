"""Calls the real, deployed sporty-tools public routes (keyless). Runs only when SLIP_LIVE=1 (the backend workflow sets it)."""
import asyncio
import json
import os
import pathlib
import pytest
from fastapi.testclient import TestClient

from conftest import FakeLLM, call, converse, hdr, text_of, types
from evals.phone import Phone, build_slips
from slip_backend.app import create_app
from slip_backend.cloud import CloudClient
from slip_backend.config import Config
from slip_backend.session import Session
from slip_backend.setup_state import STEPS, SetupState

pytestmark = pytest.mark.skipif(os.getenv("SLIP_LIVE") != "1", reason="live network test")

BASE = os.getenv("SLIP_TOOLS_BASE", "https://sporty-tools.vjumbo264.workers.dev")
ROOT = pathlib.Path(__file__).resolve().parents[3]
SLIP = json.loads((ROOT / "docs" / "fixtures" / "valid" / "slip.json").read_text())


def run(coro):
    return asyncio.run(coro)


def test_predictions_route_returns_locked_premier_league_data():
    async def go():
        c = CloudClient(BASE)
        try:
            return await c.predictions()
        finally:
            await c.aclose()

    d = run(go())
    assert isinstance(d["predictions"], list)
    for p in d["predictions"]:
        assert p["league"] == "Premier League" and 0 < p["pHome"] < 1 and abs(p["pHome"] + p["pDraw"] + p["pAway"] - 1) < 0.02


def test_analyze_route_rates_or_says_not_covered_and_never_invents():
    async def go():
        c = CloudClient(BASE)
        try:
            return await c.analyze(SLIP["selections"])
        finally:
            await c.aclose()

    a = run(go())
    assert a["totalOdds"] > 0 and len(a["selections"]) == len(SLIP["selections"])
    for s in a["selections"]:
        pr = s.get("prediction") or {}
        assert pr.get("status") in ("rated", "not_covered", "no_rating", "unrated", None) or "probability" not in pr


def test_edit_route_removes_started_games_without_touching_sportybet():
    async def go():
        c = CloudClient(BASE)
        try:
            return await c.edit(SLIP["selections"], [{"op": "remove", "filter": {"status": "started"}}])
        finally:
            await c.aclose()

    r = run(go())
    assert all(s["eventStatus"] == "not_started" for s in r["slip"]["selections"])


def test_public_routes_refuse_browser_origins_and_send_no_cors():
    import httpx
    r = httpx.get(BASE + "/public/v1/predictions", headers={"origin": "https://evil.example", "user-agent": "slip-assistant-ci/1"}, timeout=20)
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}
    assert r.status_code in (403, 400)


def test_full_chain_ws_agent_phone_and_real_sporty_tools():
    """A10 end-to-end check: fake phone + real backend/agent + real sporty-tools public routes."""
    import httpx
    real_preds = httpx.get(BASE + "/public/v1/predictions", headers={"user-agent": "slip-assistant-ci/1"}, timeout=20).json().get("predictions", [])
    slips = build_slips(real_preds)
    phone = Phone(slips)
    script = [
        [call("edit_slip", operations=[{"op": "remove", "filter": {"status": "started"}}])],
        [call("analyze_slip")],
        [call("build_code")],
        [{"content": "Removed the started games and built your new code."}],
        [call("get_ratings")],
        [call("show_matches", source="ratings")],
        [{"content": "Here are the Premier League ratings."}],
    ]
    cfg = Config(preload_codes=True, auto_cards=True)
    setup = SetupState(model="e2e-scripted")
    for sid, _ in STEPS:
        setup.set(sid, "done")
    session = Session()
    cloud = CloudClient(BASE)
    app = create_app(cfg, FakeLLM(script), cloud, setup, lambda: "released", session)
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/ws", headers=hdr(session)) as ws:
                assert json.loads(ws.receive_text())["type"] == "status"
                ev1 = converse(ws, "Remove the games that already started from MIXED01 and give me a new code", phone.handle, mid="m1")
                ev2 = converse(ws, "Show me Premier League ratings", phone.handle, mid="m2")
    finally:
        try:
            run(cloud.aclose())
        except RuntimeError:
            pass

    assert phone.requests == ["load_code", "build_code"]
    blocks1 = {e["block"]["type"]: e["block"] for e in ev1 if e["type"] == "ui.block"}
    assert "compare" in blocks1 and "code_card" in blocks1
    assert blocks1["code_card"]["code"] == "NEWC001"
    removed_homes = {r["home"] for r in blocks1["compare"]["removed"]}
    assert removed_homes == {"Arsenal", "Liverpool"}
    assert blocks1["compare"]["after"]["count"] == len(slips["MIXED01"]["selections"]) - 2
    assert "Removed the started games" in text_of(ev1)
    assert types(ev1)[-1] == "message.end"

    blocks2 = [e["block"] for e in ev2 if e["type"] == "ui.block"]
    if real_preds:
        assert any(b["type"] == "matches_list" and b["matches"] for b in blocks2)
    assert types(ev2)[-1] == "message.end"
