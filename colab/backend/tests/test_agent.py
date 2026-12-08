import json
import time
import pytest
from conftest import SLIP, FakeCloud, call, converse, hdr, send, text_of, types
from slip_backend.agent import extract_inline_calls
from slip_backend.config import Config


def phone_ok(name, args):
    if name == "load_code":
        return {"ok": True, "result": SLIP}
    if name == "build_code":
        return {"ok": True, "result": {"code": "NEW777", "shareUrl": "https://example.test/NEW777", "expires": "2026-12-13", "rejected": []}}
    return {"ok": False, "error": {"code": "not_available", "message": "n"}}


def test_check_a_code_full_flow(make):
    client, app, s = make([[call("load_code", code="ABC123")], [call("show_slip")], [{"content": "Your slip has 3 picks. The chance all rated picks win is 23%."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        assert json.loads(ws.receive_text())["type"] == "status"
        ev = converse(ws, "Check my code ABC123", phone_ok)
    t = types(ev)
    assert t.index("tool.start") < t.index("tool.request") < t.index("tool.end") < t.index("ui.block") < t.index("message.end")
    start = next(e for e in ev if e["type"] == "tool.start")
    assert start["label"] == "Loading your code"
    block = next(e["block"] for e in ev if e["type"] == "ui.block")
    assert block["type"] == "slip_card" and block["ratedCount"] == 2 and block["unratedCount"] == 1
    assert block["allWinChance"] == pytest.approx(0.42 * 0.55)
    assert {r["status"] for r in block["selections"]} >= {"ended", "not_started"}
    assert any(e["type"] == "slip.state" for e in ev)
    assert "23%" in text_of(ev)


def test_remove_started_and_rebuild(make):
    script = [[call("load_code", code="ABC123")], [call("edit_slip", operations=[{"op": "remove", "filter": {"status": "started"}}])],
              [call("build_code")], [call("show_compare")], [call("show_code")], [{"content": "I removed the game that already ended and built a new code."}]]
    client, app, s = make(script)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Remove the games that already started and give me a new code", phone_ok)
    blocks = {e["block"]["type"]: e["block"] for e in ev if e["type"] == "ui.block"}
    assert blocks["code_card"]["code"] == "NEW777"
    assert blocks["compare"]["before"]["count"] == 3 and blocks["compare"]["after"]["count"] == 2
    assert [r["home"] for r in blocks["compare"]["removed"]] == ["Arsenal"]
    build_req = next(e for e in ev if e["type"] == "tool.request" and e["name"] == "build_code")
    assert len(build_req["args"]["selections"]) == 2 and set(build_req["args"]["selections"][0]) == {"eventId", "marketId", "specifier", "outcomeId"}
    labels = [e["label"] for e in ev if e["type"] == "tool.start"]
    assert labels == ["Loading your code", "Editing your slip", "Building your new code"]


def test_expired_code_is_explained_not_crashed(make):
    client, app, s = make([[call("load_code", code="OLD1")], [{"content": "That code has expired. Please send a newer one."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "check OLD1", lambda n, a: {"ok": False, "error": {"code": "expired_code", "message": "x"}})
    assert next(e for e in ev if e["type"] == "tool.end")["ok"] is False
    assert "expired" in text_of(ev) and types(ev)[-1] == "message.end"
    assert "expired" in json.dumps(app.state.agent.llm.calls[1])


def test_phone_silent_times_out(make):
    cfg = Config(preload_codes=False, auto_cards=False); cfg.device_timeout_s = 1
    client, app, s = make([[call("load_code", code="ABC123")], [{"content": "I could not reach SportyBet from your phone."}]], cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        t0 = time.time()
        ev = converse(ws, "check ABC123", lambda n, a: None)
    assert time.time() - t0 < 6 and "could not reach" in text_of(ev)


def test_invalid_calls_fed_back_then_honest_stop(make):
    bad = [[call("nonexistent")], [call("load_code")], [call("load_code", code=5)], [call("edit_slip", operations="x")]]
    client, app, s = make(bad)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "do it", phone_ok)
    assert "could not complete" in text_of(ev) and types(ev)[-1] == "message.end"
    assert any("Unknown tool" in json.dumps(c) for c in app.state.agent.llm.calls[1:])


def test_inline_json_tool_call_is_parsed_and_not_shown(make):
    inline = '{"name": "load_code", "arguments": {"code": "ABC123"}}'
    client, app, s = make([[{"content": inline}], [{"content": "Loaded your slip."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "check ABC123", phone_ok)
    assert "load_code" not in text_of(ev) and "Loaded your slip." in text_of(ev)
    assert any(e["type"] == "tool.request" for e in ev)
    assert extract_inline_calls("```json\n[{\"name\":\"a\",\"arguments\":{}}]\n```")[0]["function"]["name"] == "a"
    assert extract_inline_calls("Hello there") == [] and extract_inline_calls("{broken") == []


def test_guard_blocks_certainty_and_unbacked_numbers(make):
    client, app, s = make([[call("load_code", code="ABC123")], [call("analyze_slip")],
                           [{"content": "This one is a sure bet. The chance all rated picks win is 23%. Odds win 91% of the time."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "is it safe?", phone_ok)
    out = text_of(ev)
    assert "sure bet" not in out and "91" not in out and "23%" in out and "No pick is certain" in out


def test_step_limit_ends_honestly(make):
    cfg = Config(); cfg.max_steps = 3
    script = [[call("get_ratings")], [call("show_matches", source="ratings")], [call("get_ratings")], [call("show_matches", source="ratings")]]
    client, app, s = make(script, cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "ratings please", phone_ok)
    assert "ran out of steps" in text_of(ev)
    block = next(e["block"] for e in ev if e["type"] == "ui.block")
    assert block["type"] == "matches_list" and block["matches"][0]["pHome"] == 0.42


def test_split_parts_and_missing_slip(make):
    client, app, s = make([[call("edit_slip", operations=[{"op": "total"}])], [call("show_slip")], [{"content": "Load a code first."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "trim it", phone_ok)
    assert not any(e["type"] == "ui.block" for e in ev)
    assert "Load a code first" in text_of(ev)


def test_working_slip_restored_after_reconnect(make):
    client, app, s = make([[call("edit_slip", operations=[{"op": "remove", "filter": {"status": "started"}}])], [{"content": "Removed."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "remove started", phone_ok, working_slip=SLIP)
    slip = next(e["slip"] for e in ev if e["type"] == "slip.state")
    assert len(slip["selections"]) == 2


def test_show_warning_is_screened(make):
    client, app, s = make([[call("show_warning", text="This pick is guaranteed.")], [{"content": "ok."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "x", phone_ok)
    assert "guarantee" not in json.dumps([e for e in ev if e["type"] == "ui.block"])


def test_combine_two_codes(make):
    other = json.loads(json.dumps(SLIP))
    other["code"] = "ZZZ999"
    other["selections"] = [dict(other["selections"][0], eventId="sr:match:60000009", homeTeam="Brighton", awayTeam="Leeds", odds=1.5)]
    other["totalOdds"] = 1.5
    def phone(name, args):
        return {"ok": True, "result": SLIP if args.get("code") == "ABC123" else other}
    client, app, s = make([[call("load_code", code="ABC123")], [call("load_code", code="ZZZ999", add=True)], [{"content": "Combined."}]])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "check ABC123 then add ZZZ999", phone)
    slips = [e["slip"] for e in ev if e["type"] == "slip.state"]
    assert len(slips[0]["selections"]) == 3 and len(slips[-1]["selections"]) == 4


# ---- deterministic helpers (preload of typed codes, automatic cards) ----

def test_preload_loads_typed_code_without_model_calling_the_tool(make):
    cfg = Config(auto_cards=False)
    client, app, s = make([[{"content": "It has 3 picks."}]], cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Check my code ABC123", phone_ok)
    assert [e["name"] for e in ev if e["type"] == "tool.request"] == ["load_code"]
    msgs = app.state.agent.llm.calls[0]
    assert msgs[-2]["tool_calls"][0]["function"]["name"] == "load_code" and msgs[-1]["role"] == "tool"
    assert s.working_slip is not None


def test_model_loading_the_same_code_again_does_not_hit_the_phone_twice(make):
    cfg = Config(auto_cards=False)
    client, app, s = make([[call("load_code", code="ABC123")], [{"content": "Done."}]], cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Check ABC123", phone_ok)
    assert [e["name"] for e in ev if e["type"] == "tool.request"].count("load_code") == 1


def test_failed_preload_is_not_retried_against_sportybet(make):
    cfg = Config(auto_cards=False)
    client, app, s = make([[call("load_code", code="ABC123")], [{"content": "That code has expired."}]], cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Check ABC123", lambda n, a: {"ok": False, "error": {"code": "expired_code", "message": "x"}})
    assert [e["name"] for e in ev if e["type"] == "tool.request"] == ["load_code"]
    assert "expired" in text_of(ev)


def test_no_preload_for_ordinary_words(make):
    client, app, s = make([[{"content": "Hello."}]], cfg=Config(auto_cards=False))
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Hi, trim my SLIP please, Premier League only", phone_ok)
    assert not [e for e in ev if e["type"] == "tool.request"]


def test_auto_cards_when_model_forgets_to_show(make):
    script = [[call("load_code", code="ABC123")], [call("edit_slip", operations=[{"op": "remove", "filter": {"status": "started"}}])], [call("build_code")], [{"content": "Done, I built a new code."}]]
    client, app, s = make(script, cfg=Config(preload_codes=False))
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "remove started games and give a new code", phone_ok)
    kinds = [e["block"]["type"] for e in ev if e["type"] == "ui.block"]
    assert kinds == ["compare", "code_card"] and types(ev)[-1] == "message.end"


def test_auto_cards_show_slip_after_load_and_add_sentence_if_silent(make):
    client, app, s = make([[call("load_code", code="ABC123")], [{"content": ""}]], cfg=Config(preload_codes=False))
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "look at ABC123", phone_ok)
    assert [e["block"]["type"] for e in ev if e["type"] == "ui.block"] == ["slip_card"]
    assert "cards show the details" in text_of(ev)


def test_no_duplicate_cards_when_model_shows_them(make):
    client, app, s = make([[call("load_code", code="ABC123")], [call("show_slip")], [{"content": "ok"}]], cfg=Config(preload_codes=False))
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "look at ABC123", phone_ok)
    assert [e["block"]["type"] for e in ev if e["type"] == "ui.block"] == ["slip_card"]


def test_no_cards_when_nothing_changed(make):
    client, app, s = make([[{"content": "Hello! Send me a code."}]], cfg=Config(preload_codes=False))
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "Hi", phone_ok)
    assert not [e for e in ev if e["type"] == "ui.block"]
