import asyncio
import json
import secrets
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from jsonschema import Draft202012Validator

from .agent import Agent, _registry, _schemas
from .cloud import CloudClient
from .config import Config
from .llm import OllamaLLM
from .release import release_gpu
from .session import Session
from .setup_state import SetupState

PROTOCOL = 1
_slip_ok = Draft202012Validator(_schemas["slip.schema.json"], registry=_registry)


def create_app(cfg: Config | None = None, llm=None, cloud: CloudClient | None = None, setup: SetupState | None = None,
               release: Callable[[], str] = release_gpu, session: Session | None = None, watchdog_period: float = 30.0) -> FastAPI:
    cfg = cfg or Config()
    llm = llm or OllamaLLM(cfg.ollama_url, cfg.model, cfg.num_ctx, cfg.temperature, cfg.llm_timeout_s)
    cloud = cloud or CloudClient(cfg.tools_base, timeout=cfg.cloud_timeout_s)
    session = session or Session()
    setup = setup or SetupState(model=cfg.model)
    agent = Agent(cfg, llm, cloud)
    state = {"ws": None, "turn": None, "released": False, "release_note": ""}

    async def do_release(reason: str) -> None:
        if state["released"]:
            return
        state["released"] = True
        state["release_note"] = reason
        await _send({"type": "error", "code": "session_ended", "message": "The AI session ended. Start it again to keep going."})
        state["release_note"] += " / " + await asyncio.get_running_loop().run_in_executor(None, release)

    async def _send(ev: dict) -> None:
        ws = state["ws"]
        if ws is None:
            return
        try:
            await ws.send_text(json.dumps({"v": PROTOCOL, **ev}, ensure_ascii=False))
        except Exception:
            state["ws"] = None

    session.emit = _send

    async def watchdog() -> None:
        while True:
            await asyncio.sleep(watchdog_period)
            if session.idle_seconds() > cfg.idle_release_s:
                await do_release("idle")
                return

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(watchdog())
        yield
        task.cancel()

    app = FastAPI(title="Slip Assistant backend", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.session, app.state.setup, app.state.agent, app.state.runtime = session, setup, agent, state

    def authed(value: str | None) -> bool:
        if not value or not value.lower().startswith("bearer "):
            return False
        return secrets.compare_digest(value[7:].strip(), session.token)

    @app.get("/health")
    async def health():
        return {"ok": True, "v": PROTOCOL}

    @app.get("/status")
    async def status(authorization: str | None = Header(default=None)):
        if not authed(authorization):
            raise HTTPException(401, "Missing or wrong token.")
        return setup.payload(session) | {"released": state["released"]}

    @app.post("/disconnect")
    async def disconnect(authorization: str | None = Header(default=None)):
        if not authed(authorization):
            raise HTTPException(401, "Missing or wrong token.")
        await do_release("user")
        return {"ok": True, "note": state["release_note"]}

    async def run_turn(msg: dict) -> None:
        try:
            await agent.run_turn(session, msg["text"], msg.get("history") or [], msg["id"])
        except asyncio.CancelledError:
            await _send({"type": "message.end", "id": msg.get("id", "")})
            raise
        except Exception:
            await _send({"type": "error", "code": "internal", "message": "Something went wrong. Please try again."})
            await _send({"type": "message.end", "id": msg.get("id", "")})
        finally:
            state["turn"] = None

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket):
        if not (authed(ws.headers.get("authorization")) or secrets.compare_digest(ws.query_params.get("token", ""), session.token)):
            await ws.close(code=4401)
            return
        await ws.accept()
        state["ws"] = ws
        await _send(setup.payload(session))
        if session.working_slip:
            await _send({"type": "slip.state", "slip": session.working_slip})
        try:
            while True:
                raw = await ws.receive_text()
                if len(raw) > cfg.ws_max_bytes:
                    await _send({"type": "error", "code": "too_large", "message": "That message was too big."})
                    continue
                try:
                    msg = json.loads(raw)
                    assert isinstance(msg, dict)
                except Exception:
                    await _send({"type": "error", "code": "invalid_json", "message": "Could not read that message."})
                    continue
                kind = msg.get("type")
                if kind == "ping":
                    await _send({"type": "pong"})
                elif kind == "chat.send":
                    session.touch()
                    text, mid = msg.get("text"), msg.get("id")
                    async def reject(code: str, message: str) -> None:
                        await _send({"type": "error", "code": code, "message": message})
                        await _send({"type": "message.end", "id": mid if isinstance(mid, str) else ""})

                    if not isinstance(text, str) or not text.strip() or len(text) > cfg.max_text or not isinstance(mid, str):
                        await reject("invalid_message", "That message could not be used.")
                        continue
                    if state["released"]:
                        await reject("session_ended", "The AI session ended. Start it again to keep going.")
                        continue
                    if state["turn"] is not None:
                        await reject("busy", "Still working on the last message.")
                        continue
                    if not session.rate_ok(cfg.max_msgs_per_min):
                        await reject("rate_limited", "Too many messages. Wait a moment.")
                        continue
                    ws_slip = msg.get("working_slip")
                    if session.working_slip is None and isinstance(ws_slip, dict) and not list(_slip_ok.iter_errors(ws_slip)):
                        session.set_slip(ws_slip)
                    if not setup.ready:
                        await reject("not_ready", "The AI is still getting ready. Please wait a moment.")
                        continue
                    state["turn"] = asyncio.create_task(run_turn(msg))
                elif kind == "tool.result":
                    session.touch()
                    fut = session.pending.get(msg.get("request_id"))
                    if fut and not fut.done():
                        fut.set_result(msg)
                elif kind == "chat.new":
                    t = state["turn"]
                    if t:
                        t.cancel()
                    session.reset()
                    await _send({"type": "slip.state", "slip": None})
                elif kind == "chat.cancel":
                    t = state["turn"]
                    if t:
                        t.cancel()
                elif kind == "session.disconnect":
                    await do_release("user")
                    await ws.close()
                    return
        except WebSocketDisconnect:
            pass
        finally:
            if state["ws"] is ws:
                state["ws"] = None

    return app
