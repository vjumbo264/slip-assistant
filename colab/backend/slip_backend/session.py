import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .guard import NumberLedger


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class Session:
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    started_ms: int = field(default_factory=now_ms)
    last_activity: float = field(default_factory=time.monotonic)
    working_slip: dict | None = None
    before_slip: dict | None = None
    analysis: dict | None = None
    analysis_for: str | None = None
    last_code: dict | None = None
    parts: list | None = None
    ratings: dict | None = None
    games: dict | None = None
    ledger: NumberLedger = field(default_factory=NumberLedger)
    pending: dict[str, asyncio.Future] = field(default_factory=dict)
    emit: Callable[[dict], Awaitable[None]] | None = None
    msg_times: list[float] = field(default_factory=list)

    def touch(self) -> None:
        self.last_activity = time.monotonic()

    def idle_seconds(self) -> float:
        return time.monotonic() - self.last_activity

    def rate_ok(self, limit: int) -> bool:
        t = time.monotonic()
        self.msg_times = [x for x in self.msg_times if t - x < 60]
        if len(self.msg_times) >= limit:
            return False
        self.msg_times.append(t)
        return True

    def slip_signature(self) -> str | None:
        s = self.working_slip
        if not s:
            return None
        return "|".join(f"{x['eventId']}:{x['marketId']}:{x.get('specifier','')}:{x['outcomeId']}:{x['odds']}" for x in s["selections"])

    def set_slip(self, slip: dict | None, remember_before: bool = False) -> None:
        if remember_before:
            self.before_slip = self.working_slip
        self.working_slip = slip
        self.analysis = None
        self.analysis_for = None

    def reset(self) -> None:
        self.working_slip = self.before_slip = self.analysis = self.analysis_for = self.last_code = self.parts = None
        self.ratings = self.games = None
        self.ledger = NumberLedger()
