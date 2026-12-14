"""
LLM plumbing: backends and the tool-calling loop.  [D9]

Backends
  * OpenAIBackend - any OpenAI-compatible endpoint (OpenAI, Gemini, Groq, local
    Ollama ...) configured in .env with LLM_BASE_URL, LLM_API_KEY, LLM_MODEL.
  * MockBackend   - no network, no cost. A scripted "agent" that follows the
    same protocol (calls a tool, then answers in JSON). It exists so the whole
    pipeline can be run and tested anywhere. Its decisions are NOT intelligent:
    never report Mock results as LLM results.
"""
import json
import os
import re
import time
from types import SimpleNamespace
from typing import Any, Callable

from pydantic import ValidationError

from .schemas import FleetDecision


class LLMError(RuntimeError):
    """The model could not produce a valid decision (triggers the fallback)."""


# ================================================================ backends
class OpenAIBackend:
    def __init__(self, temperature: float = 0.2):
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        from openai import OpenAI  # imported here so the mock path needs no openai package
        self.client = OpenAI(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY"))
        self.model = os.getenv("LLM_MODEL")
        if not self.model:
            raise LLMError("LLM_MODEL is not set (copy .env.example to .env)")
        self.temperature = temperature
        # optional: "none" switches off the model's hidden "thinking" (much faster on Ollama)
        self.reasoning_effort = os.getenv("LLM_REASONING_EFFORT") or None
        self.name = f"openai:{self.model}" + (f"[reasoning={self.reasoning_effort}]" if self.reasoning_effort else "")

    def chat(self, messages: list, tools: list | None):
        kwargs = dict(model=self.model, messages=messages, temperature=self.temperature)
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort
        if tools:
            kwargs["tools"] = tools
        res = self.client.chat.completions.create(**kwargs)
        usage = getattr(res, "usage", None)
        return res.choices[0].message, (usage.total_tokens if usage else 0)


class MockBackend:
    """Deterministic stand-in: asks for the best-response tool, then returns the
    best response nudged towards the periphery when the equity flag is on."""

    name = "mock"

    def chat(self, messages: list, tools: list | None):
        tool_msgs = [m for m in messages if (m["role"] if isinstance(m, dict) else m.role) == "tool"]
        if not tool_msgs:
            call = SimpleNamespace(id="mock-1", type="function",
                                   function=SimpleNamespace(name="best_response_plan", arguments="{}"))
            return SimpleNamespace(role="assistant", content=None, tool_calls=[call]), 0
        # we have the tool result: build the answer from it
        br = json.loads(_content(tool_msgs[-1]))
        obs = _observation_from(messages)
        fleet = dict(br)
        eq = obs.get("equity", {})
        ratio = eq.get("velogrid_ratio", eq.get("my_equity_ratio", 1))
        if ratio < eq.get("minimum", eq.get("my_minimum", 0)):
            for h, d in obs["hubs"].items():
                fleet[h] *= 1.10 if d["district"] == "periphery" else (0.95 if d["district"] == "core" else 1.0)
        answer = {
            "reflection": "Mock agent: no real reflection.",
            "lesson": "Mock agent: follow the best response.",
            "fleet": {h: round(q, 1) for h, q in fleet.items()},
            "rationale": "Mock agent: best response to the rival, nudged to the periphery if equity is low.",
            "expected_profit": 0.0,
        }
        return SimpleNamespace(role="assistant", content=json.dumps(answer), tool_calls=None), 0


def make_backend(name: str, temperature: float):
    if name == "mock":
        return MockBackend()
    if name == "openai":
        return OpenAIBackend(temperature)
    raise ValueError(f"unknown llm_backend {name!r}")


# ======================================================== tool-calling loop
# [D14] After real runs, every repair had the same cause: after using the tools the model
# answered in prose with no JSON ("no JSON object found"). This short reminder follows the
# tool results. It is a prompt change, so it is a switch (Config.json_reminder).
JSON_REMINDER = ("Tool results are above. Call more tools if you need them; when you are done, "
                 "your reply must be ONLY the JSON object with the keys reflection, lesson, fleet, "
                 "rationale, expected_profit - no text before or after it.")


def run_agent_turn(backend, system: str, user: str, tools: list,
                   tool_impls: dict[str, Callable[..., Any]], max_rounds: int,
                   json_reminder: bool = False) -> tuple[FleetDecision, dict]:
    """One agent decision: let the model call tools, then parse its final JSON.

    Returns (decision, trace). Raises LLMError if no valid decision is obtained
    (one repair attempt is made for invalid JSON)."""
    messages: list = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    trace = {"tool_calls": [], "tokens": 0, "repairs": 0, "backend": backend.name, "seconds": 0.0}
    t0 = time.time()
    try:
        return _turn(backend, messages, tools, tool_impls, max_rounds, trace, json_reminder)
    finally:
        trace["seconds"] = round(time.time() - t0, 1)


def _turn(backend, messages, tools, tool_impls, max_rounds, trace, json_reminder=False):
    repaired = False
    tool_rounds = 0
    for _ in range(max_rounds + 3):
        try:
            msg, tokens = backend.chat(messages, tools)
        except Exception as e:  # network, auth, timeout ...
            raise LLMError(f"backend error: {type(e).__name__}: {e}") from e
        trace["tokens"] += tokens or 0

        if getattr(msg, "tool_calls", None):
            messages.append(_as_dict(msg))
            for call in msg.tool_calls:
                name = call.function.name
                try:
                    args = json.loads(call.function.arguments or "{}")
                    result = tool_impls[name](**args)
                except Exception as e:
                    result = {"error": f"{type(e).__name__}: {e}"}
                trace["tool_calls"].append({"name": name, "args": call.function.arguments})
                messages.append({"role": "tool", "tool_call_id": call.id,
                                 "content": json.dumps(result)})
            if json_reminder:
                messages.append({"role": "user", "content": JSON_REMINDER})
            tool_rounds += 1
            if tool_rounds >= max_rounds:
                tools = None  # stop offering tools: force a final answer
            continue

        text = msg.content or ""
        try:
            decision = FleetDecision.model_validate(_extract_json(text))
            trace["raw_answer"] = text
            return decision, trace
        except (ValueError, ValidationError) as e:
            if repaired:
                raise LLMError(f"invalid answer after repair: {e}") from e
            repaired = True
            trace["repairs"] += 1
            trace.setdefault("repair_errors", []).append(f"{type(e).__name__}: {str(e)[:300]}")
            messages.append({"role": "assistant", "content": text})
            messages.append({"role": "user", "content":
                             f"Your answer was not valid JSON for the required schema ({e}). "
                             "Reply again with ONLY the JSON object."})
    raise LLMError("no final answer within the round limit")


# ================================================================ helpers
def _extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        raise ValueError("no JSON object found")
    return json.loads(m.group(0))


def _content(msg) -> str:
    return msg["content"] if isinstance(msg, dict) else msg.content


def _as_dict(msg) -> dict:
    """Assistant message with tool calls, in the plain dict form the API accepts back."""
    return {
        "role": "assistant",
        "content": msg.content,
        "tool_calls": [{"id": c.id, "type": "function",
                        "function": {"name": c.function.name, "arguments": c.function.arguments}}
                       for c in msg.tool_calls],
    }


def _observation_from(messages: list) -> dict:
    for m in messages:
        if (m["role"] if isinstance(m, dict) else m.role) == "user":
            match = re.search(r"<observation>(.*?)</observation>", _content(m), flags=re.S)
            if match:
                return json.loads(match.group(1))
    return {}
