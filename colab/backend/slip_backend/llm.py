import json
from typing import Any, AsyncIterator
import httpx


class LLMError(Exception):
    pass


class OllamaLLM:
    """Streams /api/chat. Yields {'content': str} and {'tool_calls': [...]} items."""

    def __init__(self, base: str, model: str, num_ctx: int = 8192, temperature: float = 0.2, timeout: float = 180.0, client: httpx.AsyncClient | None = None):
        self.base, self.model, self.num_ctx, self.temperature = base.rstrip("/"), model, num_ctx, temperature
        self.client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0))

    async def chat_stream(self, messages: list[dict], tools: list[dict]) -> AsyncIterator[dict]:
        payload = {"model": self.model, "messages": messages, "tools": tools, "stream": True,
                   "options": {"num_ctx": self.num_ctx, "temperature": self.temperature}}
        if self.model.startswith("qwen3"):
            payload["think"] = False  # Qwen3 thinks by default: slow, and the reasoning text is not for the user
        try:
            async with self.client.stream("POST", self.base + "/api/chat", json=payload) as r:
                if r.status_code != 200:
                    body = (await r.aread())[:200].decode("utf-8", "replace")
                    raise LLMError(f"Model server answered {r.status_code}: {body}")
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if obj.get("error"):
                        raise LLMError(str(obj["error"])[:200])
                    msg = obj.get("message") or {}
                    if msg.get("content"):
                        yield {"content": msg["content"]}
                    if msg.get("tool_calls"):
                        yield {"tool_calls": msg["tool_calls"]}
        except httpx.HTTPError as e:
            raise LLMError(f"Could not reach the model: {type(e).__name__}") from e

    async def ready(self) -> bool:
        try:
            r = await self.client.get(self.base + "/api/tags", timeout=5)
            return r.status_code == 200 and any(m.get("name", "").split(":")[0] == self.model.split(":")[0] and (":" not in self.model or m.get("name") == self.model or m.get("model") == self.model) for m in r.json().get("models", []))
        except Exception:
            return False
