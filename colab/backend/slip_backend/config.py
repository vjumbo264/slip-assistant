import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Config:
    model: str = field(default_factory=lambda: os.getenv("SLIP_MODEL", "qwen3:8b"))
    ollama_url: str = field(default_factory=lambda: os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"))
    tools_base: str = field(default_factory=lambda: os.getenv("SLIP_TOOLS_BASE", "https://sporty-tools.vjumbo264.workers.dev"))
    max_steps: int = field(default_factory=lambda: _int("SLIP_MAX_STEPS", 12))
    invalid_call_retries: int = 2
    idle_release_s: int = field(default_factory=lambda: _int("SLIP_IDLE_RELEASE_S", 1800))
    device_timeout_s: int = field(default_factory=lambda: _int("SLIP_DEVICE_TIMEOUT_S", 45))
    cloud_timeout_s: float = 20.0
    max_msgs_per_min: int = field(default_factory=lambda: _int("SLIP_MAX_MSGS_PER_MIN", 20))
    ws_max_bytes: int = 262_144
    max_text: int = 4000
    llm_timeout_s: float = field(default_factory=lambda: float(os.getenv("SLIP_LLM_TIMEOUT_S", "180")))
    num_ctx: int = field(default_factory=lambda: _int("SLIP_NUM_CTX", 8192))
    temperature: float = 0.2
    # Deterministic helpers so small models stay reliable (see docs/DECISIONS.md #7)
    preload_codes: bool = True
    auto_cards: bool = True
