import asyncio
import httpx


class CloudError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class CloudClient:
    """Calls the keyless public routes of sporty-tools. Never sends an API key."""

    def __init__(self, base: str, client: httpx.AsyncClient | None = None, timeout: float = 20.0, retries: int = 2):
        self.base = base.rstrip("/")
        self.client = client or httpx.AsyncClient(timeout=timeout, headers={"user-agent": "slip-assistant-backend/1"})
        self.retries = retries

    async def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        last: CloudError | None = None
        for attempt in range(self.retries + 1):
            try:
                r = await self.client.request(method, self.base + path, json=body)
            except httpx.HTTPError:
                last = CloudError("unreachable", "The rating service could not be reached.")
            else:
                if r.status_code == 200:
                    return r.json()
                try:
                    err = r.json().get("error", {})
                except Exception:
                    err = {}
                code = err.get("code", "failed")
                if r.status_code == 429:
                    raise CloudError("rate_limited", "The rating service is busy. Try again in a minute.")
                if r.status_code < 500:
                    raise CloudError(code, err.get("message", "The request was refused."))
                last = CloudError(code, err.get("message", "The rating service had a problem."))
            if attempt < self.retries:
                await asyncio.sleep(0.5 * 2 ** attempt)
        raise last or CloudError("failed", "Request failed.")

    async def edit(self, selections: list[dict], operations: list[dict]) -> dict:
        return await self._call("POST", "/public/v1/slip/edit", {"slip": {"selections": selections}, "operations": operations})

    async def analyze(self, selections: list[dict]) -> dict:
        return await self._call("POST", "/public/v1/slip/analyze", {"selections": selections})

    async def predictions(self) -> dict:
        return await self._call("GET", "/public/v1/predictions")

    async def aclose(self) -> None:
        await self.client.aclose()
