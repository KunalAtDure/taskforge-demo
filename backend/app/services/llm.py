"""LLM routing through LiteLLM. Each agent calls exactly the provider/model it is configured with.

No silent fallback: if the provider or model is unavailable, the call fails with a clear error.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.config import get_settings

PROVIDERS: dict[str, dict[str, Any]] = {
    "ollama": {"label": "Ollama (local)", "prefix": "ollama_chat", "env": None},
    "anthropic": {"label": "Anthropic", "prefix": "anthropic", "env": "ANTHROPIC_API_KEY"},
    "openai": {"label": "OpenAI", "prefix": "openai", "env": "OPENAI_API_KEY"},
    "gemini": {"label": "Google Gemini", "prefix": "gemini", "env": "GEMINI_API_KEY"},
}


class LLMError(RuntimeError):
    pass


class BudgetExceeded(LLMError):
    pass


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]
    raw_arguments: str = ""


@dataclass
class LLMResult:
    content: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    model_called: str = ""
    provider: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost: float = 0.0
    duration_ms: int = 0
    assistant_message: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    async def complete(
        self,
        *,
        provider: str,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        json_mode: bool = False,
        temperature: float = 0.1,
        agent_id: str = "",
    ) -> LLMResult: ...


def litellm_model_name(provider: str, model: str) -> str:
    if provider not in PROVIDERS:
        raise LLMError(f"Unknown provider '{provider}'")
    return f"{PROVIDERS[provider]['prefix']}/{model}"


_llm_slots: dict[tuple[int, int], Any] = {}


def _slot():
    """A process-wide limit on model calls in flight, so parallel runs queue instead of hitting provider limits."""
    import asyncio

    limit = get_settings().llm_max_concurrency
    key = (limit, id(asyncio.get_running_loop()))  # a semaphore belongs to one event loop
    if key not in _llm_slots:
        _llm_slots[key] = asyncio.Semaphore(limit)
    return _llm_slots[key]


class LiteLLMClient:
    async def complete(self, *, provider, model, messages, tools=None, json_mode=False, temperature=0.1, agent_id=""):
        import litellm

        settings = get_settings()
        kwargs: dict[str, Any] = {
            "model": litellm_model_name(provider, model),
            "messages": messages,
            "temperature": temperature,
            "timeout": settings.llm_call_timeout_seconds,
            "num_retries": 0,
        }
        if provider == "ollama":
            kwargs["api_base"] = settings.ollama_api_base
            kwargs["num_ctx"] = settings.ollama_num_ctx
            if settings.ollama_api_key:
                kwargs["api_key"] = settings.ollama_api_key
            elif settings.ollama_is_cloud:
                raise LLMError("Ollama Cloud is not configured: OLLAMA_API_KEY is not set")
        elif PROVIDERS[provider]["env"] and not os.environ.get(PROVIDERS[provider]["env"]):
            raise LLMError(f"{PROVIDERS[provider]['label']} is not configured: {PROVIDERS[provider]['env']} is not set")
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        elif json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        start = time.monotonic()
        try:
            async with _slot():
                response = await litellm.acompletion(**kwargs)
        except Exception as e:  # surfaced to the UI as the agent's error, never swapped for another model
            raise LLMError(f"{provider}/{model} call failed: {type(e).__name__}: {str(e)[:400]}") from e
        duration = int((time.monotonic() - start) * 1000)

        message = response.choices[0].message
        tool_calls: list[ToolCallRequest] = []
        for tc in getattr(message, "tool_calls", None) or []:
            raw = tc.function.arguments or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except json.JSONDecodeError:
                args = {"__invalid_json__": raw}
            tool_calls.append(ToolCallRequest(id=tc.id or f"call_{len(tool_calls)}", name=tc.function.name, arguments=args, raw_arguments=raw if isinstance(raw, str) else json.dumps(raw)))

        usage = getattr(response, "usage", None)
        try:
            cost = float(litellm.completion_cost(completion_response=response) or 0.0)
        except Exception:
            cost = 0.0  # local models and unknown pricing
        assistant: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
        if tool_calls:
            assistant["tool_calls"] = [
                {"id": t.id, "type": "function", "function": {"name": t.name, "arguments": t.raw_arguments or json.dumps(t.arguments)}}
                for t in tool_calls
            ]
        return LLMResult(
            content=message.content or "",
            tool_calls=tool_calls,
            model_called=str(getattr(response, "model", "") or model),
            provider=provider,
            prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            cost=cost,
            duration_ms=duration,
            assistant_message=assistant,
        )


_client: LLMClient = LiteLLMClient()


def get_llm() -> LLMClient:
    return _client


def set_llm(client: LLMClient) -> None:
    """Used by tests to inject a scripted client."""
    global _client
    _client = client


def extract_json(text: str) -> Any:
    """Parse a JSON object from a model reply, tolerating <think> blocks and code fences."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, flags=re.S)
    if fence:
        text = fence.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found in the reply")
    return json.loads(text[start : end + 1])


async def provider_status() -> dict[str, dict[str, Any]]:
    settings = get_settings()
    status: dict[str, dict[str, Any]] = {}
    for pid, meta in PROVIDERS.items():
        if pid == "ollama":
            label = "Ollama Cloud" if settings.ollama_is_cloud else meta["label"]
            if settings.ollama_is_cloud and not settings.ollama_api_key:
                status[pid] = {"label": label, "available": False, "models": [], "detail": "OLLAMA_API_KEY not set"}
                continue
            try:
                async with httpx.AsyncClient(timeout=10 if settings.ollama_is_cloud else 3) as client:
                    r = await client.get(f"{settings.ollama_api_base}/api/tags", headers=settings.ollama_headers)
                if r.status_code in (401, 403):
                    raise LLMError(f"HTTP {r.status_code}: check OLLAMA_API_KEY")
                r.raise_for_status()
                models = [m["name"] for m in r.json().get("models", [])]
                status[pid] = {"label": label, "available": True, "models": models, "detail": settings.ollama_api_base}
            except Exception as e:
                why = str(e) if isinstance(e, LLMError) else type(e).__name__
                status[pid] = {"label": label, "available": False, "models": [], "detail": f"Ollama not reachable at {settings.ollama_api_base} ({why})"}
        else:
            has_key = bool(os.environ.get(meta["env"]))
            status[pid] = {"label": meta["label"], "available": has_key, "models": [], "detail": f"{meta['env']} {'set' if has_key else 'not set'}"}
    return status


def model_available(status: dict[str, dict[str, Any]], provider: str, model: str) -> tuple[bool, str]:
    s = status.get(provider)
    if not s:
        return False, f"Unknown provider {provider}"
    if not s["available"]:
        return False, s["detail"]
    if provider == "ollama":
        names = set(s["models"]) | {m.split(":")[0] + ":latest" for m in s["models"] if m.endswith(":latest")}
        wanted = model if ":" in model else f"{model}:latest"
        if wanted not in names and model not in names:
            if get_settings().ollama_is_cloud:
                return False, f"Model {model} is not offered by Ollama Cloud. Pick one listed at {get_settings().ollama_api_base}/api/tags"
            return False, f"Model {model} is not pulled. Run: ollama pull {model}"
    return True, "ready"
