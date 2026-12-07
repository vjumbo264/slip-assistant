import json
import time
import pytest
from starlette.websockets import WebSocketDisconnect
from conftest import call, converse, hdr, send, types
from slip_backend.config import Config


def test_auth_required(make):
    client, app, s = make([])
    assert client.get("/health").json()["ok"] is True
    assert client.get("/status").status_code == 401
    assert client.get("/status", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post("/disconnect").status_code == 401
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws"):
            pass
    st = client.get("/status", headers=hdr(s)).json()
    assert st["ready"] is True and st["model"] == "test" and st["session_started_ms"] == s.started_ms and len(st["steps"]) == 6


def test_query_token_fallback_and_status_event(make):
    client, app, s = make([])
    with client.websocket_connect(f"/ws?token={s.token}") as ws:
        ev = json.loads(ws.receive_text())
        assert ev["type"] == "status" and ev["v"] == 1


def test_not_ready_reports_progress(make):
    client, app, s = make([], ready=False)
    app.state.setup.set("gpu", "done"); app.state.setup.set("model", "running"); app.state.setup.model_fraction = 0.5
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        st = json.loads(ws.receive_text())
        assert st["ready"] is False and 0.1 < st["progress"] < 0.5
        ev = converse(ws, "hi")
    assert any(e["type"] == "error" and e["code"] == "not_ready" for e in ev)


def test_ping_bad_json_oversize_unknown_and_invalid(make):
    cfg = Config(); cfg.ws_max_bytes = 500
    client, app, s = make([], cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        send(ws, type="ping"); assert json.loads(ws.receive_text())["type"] == "pong"
        ws.send_text("not json"); assert json.loads(ws.receive_text())["code"] == "invalid_json"
        ws.send_text("x" * 600); assert json.loads(ws.receive_text())["code"] == "too_large"
        send(ws, type="future.thing", x=1)
        send(ws, type="chat.send", id="1", text="")
        assert json.loads(ws.receive_text())["code"] == "invalid_message"
        assert json.loads(ws.receive_text())["type"] == "message.end"
        send(ws, type="ping"); assert json.loads(ws.receive_text())["type"] == "pong"


def test_rate_limit(make):
    cfg = Config(); cfg.max_msgs_per_min = 2
    client, app, s = make([[{"content": "a."}], [{"content": "b."}]] , cfg=cfg)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        converse(ws, "one", mid="1"); converse(ws, "two", mid="2")
        send(ws, type="chat.send", id="3", text="three")
        assert json.loads(ws.receive_text())["code"] == "rate_limited"
        assert json.loads(ws.receive_text()) == {"v": 1, "type": "message.end", "id": "3"}


def test_cancel(make):
    import asyncio
    class Slow:
        async def chat_stream(self, m, t):
            yield {"content": "Working. "}
            await asyncio.sleep(30)
    client, app, s = make([])
    app.state.agent.llm = Slow()
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        send(ws, type="chat.send", id="1", text="go")
        assert json.loads(ws.receive_text())["type"] == "message.delta"
        send(ws, type="chat.cancel", id="1")
        assert json.loads(ws.receive_text())["type"] == "message.end"


def test_disconnect_endpoint_and_ws_release(make):
    client, app, s = make([])
    r = client.post("/disconnect", headers=hdr(s))
    assert r.json()["ok"] is True and app.state.released_calls == [1]
    client.post("/disconnect", headers=hdr(s))
    assert app.state.released_calls == [1]  # only once
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        ev = converse(ws, "hello again")
    assert any(e.get("code") == "session_ended" for e in ev)


def test_ws_session_disconnect_releases(make):
    client, app, s = make([])
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        send(ws, type="session.disconnect")
        assert json.loads(ws.receive_text())["code"] == "session_ended"
    assert app.state.released_calls == [1]


def test_idle_auto_release(make):
    cfg = Config(); cfg.idle_release_s = 0
    client, app, s = make([], cfg=cfg, watchdog_period=0.05)
    with client:  # runs lifespan
        time.sleep(0.4)
    assert app.state.released_calls == [1] and "idle" in app.state.runtime["release_note"]


def test_chat_new_resets_slip(make):
    from conftest import SLIP
    client, app, s = make([])
    s.set_slip(SLIP)
    with client.websocket_connect("/ws", headers=hdr(s)) as ws:
        ws.receive_text()
        assert json.loads(ws.receive_text())["type"] == "slip.state"
        send(ws, type="chat.new")
        ev = json.loads(ws.receive_text())
        assert ev["type"] == "slip.state" and ev["slip"] is None
    assert s.working_slip is None
