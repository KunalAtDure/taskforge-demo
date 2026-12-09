"""Agent runtime: the only path from an agent to a model or a tool.

Records every model call (actual model reported, tokens, cost) and every tool call, enforces the
run's token budget and cancellation, and validates structured outputs against Pydantic schemas.
"""

from __future__ import annotations

import json
import time
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.models.db import AgentExecution, Run, ToolCall, session
from app.services.events import bus
from app.services.llm import BudgetExceeded, LLMError, LLMResult, extract_json, get_llm

T = TypeVar("T", bound=BaseModel)


class RunCancelled(RuntimeError):
    pass


class AgentFailed(RuntimeError):
    pass


ToolFn = Callable[[dict[str, Any]], Awaitable[str] | str]


class Tool:
    def __init__(self, name: str, description: str, parameters: dict[str, Any], fn: ToolFn):
        self.name, self.description, self.parameters, self.fn = name, description, parameters, fn

    def spec(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


def schema_prompt(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=None)


class AgentRuntime:
    def __init__(self, run_id: int, execution_id: int, agent_id: str, provider: str, model: str, temperature: float):
        self.run_id, self.execution_id, self.agent_id = run_id, execution_id, agent_id
        self.provider, self.model, self.temperature = provider, model, temperature
        self.settings = get_settings()

    # Bookkeeping
    def activity(self, text: str, event_type: str | None = None, data: dict[str, Any] | None = None) -> None:
        with session() as db:
            ex = db.get(AgentExecution, self.execution_id)
            ex.activity = text[:500]
            db.commit()
        if event_type:
            bus.publish(event_type, text, run_id=self.run_id, agent_id=self.agent_id, data=data or {})

    def check(self) -> None:
        with session() as db:
            run = db.get(Run, self.run_id)
            if run.cancel_requested:
                raise RunCancelled("Run cancelled by user")
            if run.tokens_total >= self.settings.run_token_budget:
                raise BudgetExceeded(f"Token budget of {self.settings.run_token_budget:,} reached ({run.tokens_total:,} used)")

    def _record_llm(self, result: LLMResult) -> None:
        tokens = result.prompt_tokens + result.completion_tokens
        with session() as db:
            ex = db.get(AgentExecution, self.execution_id)
            ex.prompt_tokens += result.prompt_tokens
            ex.completion_tokens += result.completion_tokens
            ex.cost += result.cost
            ex.llm_calls += 1
            called = f"{result.provider}/{result.model_called}"
            if called not in (ex.models_called or []):
                ex.models_called = [*(ex.models_called or []), called]
            run = db.get(Run, self.run_id)
            run.tokens_total += tokens
            run.cost_total += result.cost
            db.commit()
        bus.publish(
            "llm.call",
            f"{self.provider}/{result.model_called} · {tokens:,} tokens · {result.duration_ms / 1000:.1f}s",
            run_id=self.run_id,
            agent_id=self.agent_id,
            data={"tokens": tokens, "model": result.model_called, "provider": result.provider, "duration_ms": result.duration_ms, "cost": result.cost},
        )

    async def call(self, messages: list[dict[str, Any]], tools: list[Tool] | None = None, json_mode: bool = False) -> LLMResult:
        self.check()
        try:
            result = await get_llm().complete(
                provider=self.provider,
                model=self.model,
                messages=messages,
                tools=[t.spec() for t in tools] if tools else None,
                json_mode=json_mode,
                temperature=self.temperature,
                agent_id=self.agent_id,
            )
        except LLMError:
            raise
        self._record_llm(result)
        return result

    # Structured output
    async def structured(self, system: str, user: str, schema: type[T]) -> T:
        messages = [
            {"role": "system", "content": f"{system}\n\nReply with ONE JSON object only, matching this JSON schema:\n{schema_prompt(schema)}"},
            {"role": "user", "content": user},
        ]
        last_error = ""
        for attempt in range(3):
            result = await self.call(messages, json_mode=True)
            try:
                return schema.model_validate(extract_json(result.content))
            except (ValueError, ValidationError) as e:
                last_error = str(e)[:800]
                messages += [
                    {"role": "assistant", "content": result.content[:4000]},
                    {"role": "user", "content": f"That reply was not valid for the schema: {last_error}\nReply again with one corrected JSON object only."},
                ]
                self.activity(f"Output did not match the schema; asking for a correction ({attempt + 1}/2)", "agent.retry")
        raise AgentFailed(f"No valid structured output after 3 attempts: {last_error}")

    # Tool loop
    async def tool_loop(self, system: str, user: str, tools: list[Tool], finish_schema: type[T], max_steps: int) -> T:
        finish = Tool(
            "finish",
            "Call this exactly once when the task is complete, with your final structured result.",
            finish_schema.model_json_schema(),
            lambda args: "finished",
        )
        all_tools = [*tools, finish]
        by_name = {t.name: t for t in all_tools}
        messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        nudges = 0
        for step in range(1, max_steps + 1):
            left = max_steps - step + 1
            offered = all_tools
            if left == 1:
                # Last step: only `finish` is on offer, so the agent hands over its best result
                # instead of the run failing on the step limit.
                messages.append({"role": "user", "content": "This is your last step. Call `finish` now with your best result from what you have done so far."})
                offered = [finish]
            elif left == 3 and max_steps > 4:
                messages.append({"role": "user", "content": "You have 3 steps left, including `finish`. Stop exploring and wrap up."})
            result = await self.call(messages, tools=offered)
            calls = result.tool_calls or self._tool_calls_from_text(result.content, by_name)
            if not calls:
                nudges += 1
                if nudges > 3:
                    raise AgentFailed("The model stopped calling tools before finishing")
                messages += [
                    {"role": "assistant", "content": result.content or ""},
                    {"role": "user", "content": "Continue by calling one of the available tools. When everything is done, call `finish`."},
                ]
                continue
            messages.append(result.assistant_message if result.tool_calls else {"role": "assistant", "content": result.content})
            for call in calls:
                if call.name == "finish":
                    try:
                        output = finish_schema.model_validate(call.arguments)
                    except ValidationError as e:
                        self._append_tool_result(messages, call, f"Invalid finish arguments: {str(e)[:600]}. Call finish again with valid arguments.", result.tool_calls)
                        continue
                    self._log_tool("finish", call.arguments, True, "finished", 0)
                    return output
                tool = by_name.get(call.name) if offered is all_tools else None
                text = await self._execute(tool, call.name, call.arguments)
                self._append_tool_result(messages, call, text, result.tool_calls)
            self.activity(f"Step {step}/{max_steps}")
        raise AgentFailed(f"Step limit of {max_steps} reached without calling finish")

    @staticmethod
    def _tool_calls_from_text(content: str, by_name: dict[str, Tool]):
        """Some local models write the tool call as JSON text instead of a native tool call."""
        from app.services.llm import ToolCallRequest

        try:
            data = extract_json(content)
        except (ValueError, json.JSONDecodeError):
            return []
        name = data.get("name") or data.get("tool")
        args = data.get("arguments") or data.get("parameters") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except json.JSONDecodeError:
                return []
        if name in by_name and isinstance(args, dict):
            return [ToolCallRequest(id="text_call", name=name, arguments=args)]
        return []

    @staticmethod
    def _append_tool_result(messages, call, text: str, native: bool) -> None:
        if native:
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text})
        else:
            messages.append({"role": "user", "content": f"Result of {call.name}:\n{text}"})

    async def _execute(self, tool: Tool | None, name: str, args: dict[str, Any]) -> str:
        self.check()
        if tool is None:
            self._log_tool(name, args, False, "Unknown tool", 0)
            return f"Error: unknown tool '{name}'. Use only the tools provided."
        if "__invalid_json__" in args:
            self._log_tool(name, args, False, "Invalid JSON arguments", 0)
            return "Error: arguments were not valid JSON."
        start = time.monotonic()
        try:
            out = tool.fn(args)
            if hasattr(out, "__await__"):
                out = await out  # type: ignore[misc]
            ok, text = True, str(out)
        except Exception as e:  # tool errors go back to the model, not up the stack
            ok, text = False, f"Error: {e}"
        duration = int((time.monotonic() - start) * 1000)
        self._log_tool(name, args, ok, text, duration)
        return text[:12000]

    def _log_tool(self, name: str, args: dict[str, Any], ok: bool, text: str, duration_ms: int) -> None:
        shown_args = {k: (v if not isinstance(v, str) or len(v) < 300 else v[:300] + "…") for k, v in args.items()}
        with session() as db:
            db.add(ToolCall(run_id=self.run_id, execution_id=self.execution_id, agent_id=self.agent_id, tool=name, args=shown_args, ok=ok, result_summary=text[:2000], duration_ms=duration_ms))
            db.commit()
        target = args.get("path") or args.get("pattern") or args.get("test_file") or ""
        bus.publish(
            "tool.call",
            f"{name}({target})" + ("" if ok else " failed"),
            run_id=self.run_id,
            agent_id=self.agent_id,
            data={"tool": name, "ok": ok, "args": shown_args, "duration_ms": duration_ms},
        )
