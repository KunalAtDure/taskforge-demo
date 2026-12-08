"""The real LiteLLM -> Ollama path, against a local fake Ollama server (no mocks inside LiteLLM)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.services.llm import LiteLLMClient, LLMError, provider_status


class FakeOllama(BaseHTTPRequestHandler):
    requests: list[dict] = []

    def log_message(self, *args):  # quiet
        pass

    def do_GET(self):
        if self.path == "/api/tags":
            self._send({"models": [{"name": "qwen2.5-coder:14b"}, {"name": "llama3.1:8b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.requests.append(body)
        if body["model"] == "missing:1b":
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"model \\"missing:1b\\" not found, try pulling it first"}')
            return
        message = {"role": "assistant", "content": ""}
        if body.get("tools"):
            message["tool_calls"] = [{"function": {"name": "read_file", "arguments": {"path": "src/App.tsx"}}}]
        else:
            message["content"] = '{"ok": true}'
        self._send({"model": body["model"], "created_at": "2026-12-08T00:00:00Z", "done": True, "done_reason": "stop", "message": message, "prompt_eval_count": 50, "eval_count": 10})

    def _send(self, data):
        raw = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


@pytest.fixture
def ollama(settings, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings.ollama_api_base = f"http://127.0.0.1:{server.server_port}"
    FakeOllama.requests = []
    yield server
    server.shutdown()


async def test_tool_call_round_trip_through_litellm(ollama):
    tools = [{"type": "function", "function": {"name": "read_file", "description": "Read", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}}}}]
    r = await LiteLLMClient().complete(provider="ollama", model="qwen2.5-coder:14b", messages=[{"role": "user", "content": "go"}], tools=tools)
    sent = FakeOllama.requests[0]
    assert sent["model"] == "qwen2.5-coder:14b" and sent["options"]["num_ctx"] == 16384 and sent["tools"][0]["function"]["name"] == "read_file"
    assert r.tool_calls[0].name == "read_file" and r.tool_calls[0].arguments == {"path": "src/App.tsx"}
    assert r.model_called.endswith("qwen2.5-coder:14b") and r.prompt_tokens == 50 and r.completion_tokens == 10


async def test_json_mode_through_litellm(ollama):
    r = await LiteLLMClient().complete(provider="ollama", model="llama3.1:8b", messages=[{"role": "user", "content": "go"}], json_mode=True)
    assert json.loads(r.content) == {"ok": True}
    assert FakeOllama.requests[0].get("format") == "json"


async def test_missing_model_is_an_error_not_a_fallback(ollama):
    with pytest.raises(LLMError, match="missing:1b"):
        await LiteLLMClient().complete(provider="ollama", model="missing:1b", messages=[{"role": "user", "content": "go"}])
    assert [q["model"] for q in FakeOllama.requests] == ["missing:1b"]


async def test_provider_status_lists_pulled_models(ollama):
    s = await provider_status()
    assert s["ollama"]["available"] and "llama3.1:8b" in s["ollama"]["models"]
