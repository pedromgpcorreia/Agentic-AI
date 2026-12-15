"""The board's CrewAI crew, driven by a scripted fake LLM (no network, no Ollama) [D15-D20]."""
import json

import pytest

crewai = pytest.importorskip("crewai")
from crewai.llms.base_llm import BaseLLM  # noqa: E402
from pydantic import PrivateAttr  # noqa: E402

from aura import board as bd  # noqa: E402
from aura.config import Config  # noqa: E402
from aura.model import AuraModel  # noqa: E402


@pytest.fixture(scope="module")
def ctx():
    m = AuraModel(Config(ticks=4))
    m.run()
    return m._board_context()


@pytest.fixture(scope="module")
def ref(ctx):
    return bd.DeterministicBoard().meet(ctx)


ROLES = {"Urban Mobility Market Analyst": "analyst", "Game-Theoretic Fleet Strategist": "quant",
         "Municipal Transit Regulator": "regulator", "Managing Partner, VeloGrid Strategy Board": "partner"}


class FakeLLM(BaseLLM):
    """Scripted text LLM (ReAct format). `script[agent]` is a list of replies; each reply is a
    dict (final answer as JSON) or a tool name to call first."""
    _script: dict = PrivateAttr(default_factory=dict)
    _calls: dict = PrivateAttr(default_factory=dict)

    def supports_function_calling(self) -> bool:
        return False

    def call(self, messages, tools=None, callbacks=None, available_functions=None, from_task=None,
             from_agent=None, response_model=None, **kwargs):
        who = ROLES[from_agent.role]
        n = self._calls.get(who, 0)
        self._calls[who] = n + 1
        replies = self._script[who]
        r = replies[min(n, len(replies) - 1)]
        if isinstance(r, str):
            return f"Thought: I need data.\nAction: {r}\nAction Input: {{}}"
        return "Thought: I now know the final answer\nFinal Answer: " + json.dumps(r)


def fake_board(script):
    llm = FakeLLM(model="fake")
    llm._script = script
    return bd.CrewBoard(Config(board=True, llm_backend="openai"), llm_factory=lambda t: llm), llm


def test_crew_runs_tools_and_verifier_rejects_then_accepts(ctx, ref):
    o = ref.outputs
    wrong = dict(o["quant"], expected_weekly_profit=o["quant"]["expected_weekly_profit"] + 999)
    crew, llm = fake_board({"analyst": ["market_snapshot", o["analyst"]],
                            "quant": ["best_response_plan", wrong, o["quant"]],
                            "regulator": [o["regulator"]], "partner": [o["partner"]]})
    res = crew.meet(ctx)
    assert res.engine == "crewai-sequential"
    assert res.rejections == {"analyst": 0, "quant": 1, "regulator": 0, "partner": 0}
    assert res.brief.sdg_audit.recommendation_changed
    assert res.brief.sdg_audit.final_plan_equity >= ctx.cfg.equity_threshold


def test_board_falls_back_when_the_partner_keeps_breaking_the_rule(ctx, ref):
    o = ref.outputs
    bad = json.loads(json.dumps(o["partner"]))
    bad["recommended_fleet_by_hub"] = o["quant"]["fleet_by_hub"]       # ignores the equity breach
    crew, _ = fake_board({"analyst": [o["analyst"]], "quant": [o["quant"]],
                          "regulator": [o["regulator"]], "partner": [bad]})
    res = bd.Board(Config(board=True), engine=crew).meet(ctx)
    assert res.engine.startswith("deterministic (fallback")
    assert res.error
    assert res.brief.sdg_audit.final_plan_equity >= ctx.cfg.equity_threshold


def test_hierarchical_crew_can_be_built(ctx):
    """[D18] The class topology switch: a manager LLM delegates (not run here)."""
    llm = FakeLLM(model="fake")
    crew = bd.CrewBoard(Config(board=True, board_process="hierarchical"), llm_factory=lambda t: llm)
    c = crew.build(ctx, {"analyst": 0, "quant": 0, "regulator": 0, "partner": 0})
    assert c.process.value == "hierarchical" and len(c.tasks) == 4
