import time
from .session import Session

STEPS = [
    ("gpu", "Checking the graphics card"),
    ("tools", "Installing the AI tools"),
    ("model", "Downloading the AI model (the first time takes a few minutes)"),
    ("backend", "Starting the assistant"),
    ("tunnel", "Opening the secure link to your phone"),
    ("ready", "Getting the AI ready"),
]


class SetupState:
    """Setup progress shown in the app. The notebook updates it; the backend reports it as status events."""

    def __init__(self, model: str = "", gpu: str | None = None):
        self.states = {i: "pending" for i, _ in STEPS}
        self.model, self.gpu, self.message = model, gpu, "The first start takes a few minutes."
        self.model_fraction = 0.0
        self.log: list[str] = []

    def set(self, step: str, state: str, message: str | None = None) -> None:
        self.states[step] = state
        if message:
            self.message = message
        self.log.append(f"{time.strftime('%H:%M:%S')} {step}: {state}" + (f" - {message}" if message else ""))
        self.log = self.log[-200:]

    @property
    def ready(self) -> bool:
        return all(v == "done" for v in self.states.values())

    def progress(self) -> float:
        total = len(STEPS)
        done = sum(1 for v in self.states.values() if v == "done")
        extra = self.model_fraction if self.states["model"] == "running" else 0.0
        return round(min(1.0, (done + extra) / total), 3)

    def payload(self, session: Session) -> dict:
        return {"v": 1, "type": "status", "steps": [{"id": i, "label": l, "state": self.states[i]} for i, l in STEPS],
                "progress": 1.0 if self.ready else self.progress(), "ready": self.ready, "model": self.model, "gpu": self.gpu,
                "session_started_ms": session.started_ms, "message": self.message}
