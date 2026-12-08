"""The real LiteLLM -> Ollama path, against a local fake Ollama server (no mocks inside LiteLLM)."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.services.llm import LiteLLMClient, LLMError, provider_status


class FakeOllama(BaseHTTPRequestHandler):
    requests: list[dict] = []
    auth_headers: list[tuple[str, str | None]] = []  # (path, Authorization header)
    required_key: str | None = None  # when set, behaves like Ollama Cloud and rejects other keys

    def log_message(self, *args):  # quiet
        pass

    def _authorized(self) -> bool:
        auth = self.headers.get("Authorization")
        FakeOllama.auth_headers.append((self.path, auth))
        if FakeOllama.required_key and auth != f"Bearer {FakeOllama.required_key}":
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"unauthorized"}')
            return False
        return True

    def do_GET(self):
        if not self._authorized():
            return
        if self.path == "/api/tags":
            self._send({"models": [{"name": "qwen2.5-coder:14b"}, {"name": "llama3.1:8b"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if not self._authorized():
            return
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
    # After each reply LiteLLM looks up model info at /api/show through a shared, keep-alive *sync* client on the
    # event loop; across tests that pooled connection can deadlock against the fake server. Not under test here.
    from litellm.llms.ollama.common_utils import OllamaModelInfo

    monkeypatch.setattr(OllamaModelInfo, "get_runtime_model_info", lambda self, model, api_base=None, api_key=None: {})
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)  # LiteLLM calls /api/show synchronously after each reply
    threading.Thread(target=server.serve_forever, daemon=True).start()
    settings.ollama_api_base = f"http://127.0.0.1:{server.server_port}"
    FakeOllama.requests = []
    FakeOllama.auth_headers = []
    FakeOllama.required_key = None
    yield server
    server.shutdown()
    FakeOllama.required_key = None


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


def auth_for(path: str) -> list[str | None]:
    # LiteLLM also calls /api/show for model info after each reply; only chat and tags matter here.
    return [auth for p, auth in FakeOllama.auth_headers if p == path]


async def test_local_ollama_sends_no_auth_header(ollama):
    await LiteLLMClient().complete(provider="ollama", model="llama3.1:8b", messages=[{"role": "user", "content": "go"}], json_mode=True)
    await provider_status()
    assert auth_for("/api/chat") == [None] and auth_for("/api/tags") == [None]


async def test_ollama_api_key_is_sent_on_chat_and_tags(ollama, settings):
    FakeOllama.required_key = "test-cloud-key"
    settings.ollama_api_key = "test-cloud-key"
    r = await LiteLLMClient().complete(provider="ollama", model="llama3.1:8b", messages=[{"role": "user", "content": "go"}], json_mode=True)
    s = await provider_status()
    assert json.loads(r.content) == {"ok": True}
    assert s["ollama"]["available"] and "llama3.1:8b" in s["ollama"]["models"]
    assert auth_for("/api/chat") == ["Bearer test-cloud-key"] and auth_for("/api/tags") == ["Bearer test-cloud-key"]


async def test_wrong_ollama_key_is_reported_not_hidden(ollama, settings):
    FakeOllama.required_key = "right-key"
    settings.ollama_api_key = "wrong-key"
    s = await provider_status()
    assert not s["ollama"]["available"] and "401" in s["ollama"]["detail"]
    with pytest.raises(LLMError):
        await LiteLLMClient().complete(provider="ollama", model="llama3.1:8b", messages=[{"role": "user", "content": "go"}])


async def test_ollama_cloud_without_key_refuses_before_calling(settings):
    settings.ollama_api_base = "https://ollama.com"
    settings.ollama_api_key = ""
    s = await provider_status()
    assert s["ollama"]["label"] == "Ollama Cloud" and not s["ollama"]["available"] and "OLLAMA_API_KEY" in s["ollama"]["detail"]
    with pytest.raises(LLMError, match="OLLAMA_API_KEY"):
        await LiteLLMClient().complete(provider="ollama", model="gpt-oss:120b", messages=[{"role": "user", "content": "go"}])
