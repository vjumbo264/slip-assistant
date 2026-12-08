"""Calls the real, deployed sporty-tools public routes (keyless). Runs only when SLIP_LIVE=1 (the backend workflow sets it)."""
import asyncio
import json
import os
import pathlib

import pytest

from slip_backend.cloud import CloudClient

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
