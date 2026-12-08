"""Honesty guard: forbidden wording and unbacked percentages never reach the user."""
import re
from typing import Iterable

# Forbidden certainty language (build prompt section 2). Kept only here and in tests.
FORBIDDEN = [
    r"sure[\s-]*bets?", r"bankers?", r"guarantee[ds]?", r"guaranteeing", r"locks?", r"can'?t lose", r"cannot lose",
    r"can'?t fail", r"cannot fail", r"fixed match(?:es)?", r"fixed game(?:s)?", r"100%\s*win",
    r"risk[\s-]*free", r"sure[\s-]*fire", r"surefire", r"certain win", r"sure win", r"easy money", r"no[\s-]*brainer",
]
FORBIDDEN_RE = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(FORBIDDEN) + r")(?![A-Za-z])", re.I)

SAFE_SENTENCE = "No pick is certain, and any slip can lose."
UNBACKED_SENTENCE = "I can't confirm that figure, so I won't state it."

PERCENT_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent\b)", re.I)
NUM_RE = re.compile(r"\d+(?:\.\d+)?")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")


def contains_forbidden(text: str) -> bool:
    return bool(FORBIDDEN_RE.search(text))


def numbers_in(text: str) -> set[float]:
    return {float(n) for n in NUM_RE.findall(text)}


class NumberLedger:
    """Every number the user or a tool has produced. Percentages the model states must match one of them."""
    def __init__(self) -> None:
        self.values: set[float] = set()

    def add_text(self, text: str) -> None:
        self.values |= numbers_in(text)

    def backs_percent(self, pct: float) -> bool:
        for v in self.values:
            if abs(v - pct) <= 0.5 or abs(v * 100 - pct) <= 0.5:
                return True
        return False


def sanitize_sentence(sentence: str, ledger: NumberLedger | None) -> tuple[str, bool]:
    """Returns (safe sentence, changed)."""
    if contains_forbidden(sentence):
        return SAFE_SENTENCE, True
    if ledger is not None:
        for m in PERCENT_RE.finditer(sentence):
            if not ledger.backs_percent(float(m.group(1))):
                return UNBACKED_SENTENCE, True
    return sentence, False


def sanitize_text(text: str, ledger: NumberLedger | None = None) -> str:
    out = []
    for piece in re.findall(r"[^\n]+?(?:[.!?](?=\s|$)|$)|\n+|\s+", text, re.S):
        if piece.strip():
            lead = piece[: len(piece) - len(piece.lstrip())]
            out.append(lead + sanitize_sentence(piece.strip(), ledger)[0])
        else:
            out.append(piece)
    return "".join(out)


class StreamGuard:
    """Buffers streamed text until a sentence ends, then releases it sanitized."""
    def __init__(self, ledger: NumberLedger | None = None, max_buffer: int = 220) -> None:
        self.ledger, self.buf, self.max_buffer = ledger, "", max_buffer
        self.changed = False

    def feed(self, chunk: str) -> list[str]:
        self.buf += chunk
        out: list[str] = []
        while True:
            m = re.search(r"[.!?](\s|$)|\n", self.buf)
            if not m or (m.end() == len(self.buf) and not self.buf.endswith(("\n", " "))):
                break
            sentence, self.buf = self.buf[: m.end()], self.buf[m.end():]
            out.append(self._clean(sentence))
        if len(self.buf) > self.max_buffer:
            cut = self.buf.rfind(" ", 0, self.max_buffer)
            cut = cut if cut > 0 else self.max_buffer
            piece, self.buf = self.buf[:cut], self.buf[cut:]
            out.append(self._clean(piece))
        return [o for o in out if o]

    def flush(self) -> list[str]:
        piece, self.buf = self.buf, ""
        return [self._clean(piece)] if piece else []

    def _clean(self, s: str) -> str:
        if not s.strip():
            return s
        lead = s[: len(s) - len(s.lstrip())]
        trail = s[len(s.rstrip()):]
        safe, changed = sanitize_sentence(s.strip(), self.ledger)
        self.changed = self.changed or changed
        return lead + safe + trail
