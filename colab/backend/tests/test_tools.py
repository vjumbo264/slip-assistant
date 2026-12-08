from slip_backend.tools import validate_call, ollama_tools, TOOLS


def test_twelve_small_tools():
    assert len(TOOLS) == 12 and len(ollama_tools()) == 12
    assert all(len(t["description"]) < 160 for t in TOOLS.values())


def test_validation():
    assert validate_call("load_code", {"code": "ABC123"}) == ({"code": "ABC123"}, None)
    assert validate_call("load_code", '{"code": "ABC123"}')[0] == {"code": "ABC123"}
    assert validate_call("load_code", {})[1].startswith("Invalid")
    assert "Unknown tool" in validate_call("hack", {})[1]
    assert validate_call("load_code", {"code": "X", "extra": 1})[1]
    assert validate_call("load_code", "not json")[1]
    assert validate_call("show_choices", {"options": []})[1]
    assert validate_call("edit_slip", {"operations": [{"op": "explode"}]})[1]
    assert validate_call("build_code", None) == ({}, None)


def test_qwen3_requests_disable_thinking():
    import asyncio, json, httpx
    from slip_backend.llm import OllamaLLM
    seen = {}
    def handler(req):
        seen[req.url.path] = json.loads(req.content)
        return httpx.Response(200, text=json.dumps({"message": {"role": "assistant", "content": "ok"}, "done": True}) + "\n")
    async def go(model):
        llm = OllamaLLM("http://x", model, client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        return [i async for i in llm.chat_stream([{"role": "user", "content": "hi"}], [])]
    assert asyncio.run(go("qwen3:8b")) == [{"content": "ok"}] and seen["/api/chat"]["think"] is False
    asyncio.run(go("qwen2.5:3b")); assert "think" not in seen["/api/chat"]
