"""Verification of the agentic plumbing with scripted fake LLMs (no network)."""
import json
from types import SimpleNamespace

import pytest

from aura.config import Config
from aura.controllers import LLMController
from aura.llm import LLMError, run_agent_turn
from aura.model import AuraModel
from aura.schemas import FleetDecision


class Scripted:
    """Fake backend that returns pre-written replies in order."""
    name = "scripted"

    def __init__(self, replies):
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, tools):
        self.seen.append(list(messages))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r, 10


def text(s):
    return SimpleNamespace(role="assistant", content=s, tool_calls=None)


def tool_call(name, args):
    c = SimpleNamespace(id="c1", type="function", function=SimpleNamespace(name=name, arguments=json.dumps(args)))
    return SimpleNamespace(role="assistant", content=None, tool_calls=[c])


GOOD = json.dumps({"reflection": "r", "lesson": "l", "fleet": {"A": 10}, "rationale": "x", "expected_profit": 1.0})


def test_tool_then_answer():
    b = Scripted([tool_call("double", {"x": 2}), text(GOOD)])
    d, trace = run_agent_turn(b, "sys", "user", [{}], {"double": lambda x: 2 * x}, 4)
    assert isinstance(d, FleetDecision) and d.fleet == {"A": 10}
    assert trace["tool_calls"][0]["name"] == "double"
    assert b.seen[1][-1]["content"] == "4"            # tool result went back to the model


def test_json_reminder_follows_tool_results():
    b = Scripted([tool_call("double", {"x": 2}), text(GOOD)])
    run_agent_turn(b, "sys", "user", [{}], {"double": lambda x: 2 * x}, 4, json_reminder=True)
    sent = b.seen[1]
    assert sent[-2]["role"] == "tool" and sent[-2]["content"] == "4"
    assert sent[-1]["role"] == "user" and "ONLY the JSON object" in sent[-1]["content"]


def test_bad_json_is_repaired_once():
    b = Scripted([text("I think 10 vehicles"), text("```json\n" + GOOD + "\n```")])
    d, trace = run_agent_turn(b, "sys", "user", [], {}, 4)
    assert trace["repairs"] == 1 and d.lesson == "l"


def test_bad_json_twice_raises():
    b = Scripted([text("no"), text("still no")])
    with pytest.raises(LLMError):
        run_agent_turn(b, "sys", "user", [], {}, 4)


def test_backend_error_raises_llmerror():
    b = Scripted([TimeoutError("slow")])
    with pytest.raises(LLMError):
        run_agent_turn(b, "sys", "user", [], {}, 4)


def test_controller_falls_back_to_cournot_on_failure():
    model = AuraModel(Config(ticks=1))
    ctrl = model.controllers["VeloGrid"]
    assert isinstance(ctrl, LLMController)
    ctrl.backend = Scripted([TimeoutError("down")])
    plan, info = ctrl.decide(model.observe("VeloGrid"))
    assert info["controller"] == "cournot (fallback)"
    assert set(plan) == set(model.hubs)


def test_memory_off_hides_history():
    model = AuraModel(Config(ticks=2, memory=False))
    model.run()
    assert model.controllers["VeloGrid"].recall() == {"note": "memory disabled (ablation)"}


def test_prompt_v2_explains_penalty_and_market_flag():
    v1 = AuraModel(Config(ticks=1, prompt_version="v1"))
    v2 = AuraModel(Config(ticks=1, prompt_version="v2"))
    assert "PENALTY" not in v1.controllers["VeloGrid"].system
    assert "PENALTY" in v2.controllers["VeloGrid"].system
    o1, o2 = v1.observe("VeloGrid")["for_llm"], v2.observe("VeloGrid")["for_llm"]
    assert "social_discount_threshold" in o1["totals"]
    assert "fare_cut_penalty_15pct_above_fleet" in o2["totals"] and "my_equity_ratio" in o2["equity"]


def test_v2_flags_say_market_wide():
    from aura.model import clarify_flag
    assert "MARKET-WIDE" in clarify_flag("peripheral equity ratio 0.47 below minimum")
