"""Run the backend. Used by the Colab launcher and by CI.  python serve.py --port 8765"""
import argparse
import os
import secrets
import uvicorn
from slip_backend.app import create_app
from slip_backend.config import Config
from slip_backend.session import Session
from slip_backend.setup_state import SetupState, STEPS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--token-file", default=None)
    ap.add_argument("--assume-ready", action="store_true", help="CI: mark all setup steps done")
    a = ap.parse_args()
    cfg = Config()
    session = Session(token=os.getenv("SLIP_TOKEN") or secrets.token_urlsafe(32))
    setup = SetupState(model=cfg.model)
    if a.assume_ready:
        for i, _ in STEPS:
            setup.set(i, "done")
    if a.token_file:
        with open(a.token_file, "w") as f:
            f.write(session.token)
    uvicorn.run(create_app(cfg, session=session, setup=setup), host=a.host, port=a.port, log_level="warning", ws_max_size=cfg.ws_max_bytes)


if __name__ == "__main__":
    main()
