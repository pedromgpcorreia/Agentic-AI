"""Strategy board [D15-D20]: tools, verifiers, the SDG policy rule, the model wiring,
the cost shock, and the CrewAI crew driven by a scripted fake LLM (no network)."""
import json

import pytest

from aura import board as bd
from aura.config import Config
from aura.controllers import BOARD_RULE, LLMController
from aura.model import AuraModel


def context(ticks=4, **kw):
    """Board context after `ticks` weeks of a run without the board."""
    m = AuraModel(Config(ticks=ticks, **kw))
    m.run()
    return m._board_context()


@pytest.fixture(scope="module")
def ctx():
    return context()


@pytest.fixture(scope="module")
def ref(ctx):
    return bd.DeterministicBoard().meet(ctx)


# ------------------------------------------------------------------ tools
def test_tools_round_down_so_the_threshold_is_not_crossed(ctx):
    br = bd.tool_best_response_plan(ctx)
    at = bd.tool_scale_plan(ctx, br, ctx.cfg.discount_threshold)
    assert sum(at.values()) <= ctx.cfg.discount_threshold
    assert not bd.tool_evaluate_plan(ctx, at)["fare_cut_penalty_15pct_applies"]


def test_rebalance_reaches_the_equity_minimum(ctx):
    plan = bd.tool_best_response_plan(ctx)
    assert bd.tool_audit_plan(ctx, plan)["equity_breach"]          # profit-max plan starves the periphery
    out = bd.tool_rebalance_for_equity(ctx, plan)
    assert out["plan_equity_ratio"] >= ctx.cfg.equity_threshold
    assert abs(sum(out["fleet"].values()) - sum(plan.values())) <= 1.0   # same total, only moved


# -------------------------------------------------------------- verifiers
def test_deterministic_brief_passes_every_verifier(ctx, ref):
    o = ref.outputs
    quant = bd.QuantPlan(**o["quant"])
    assert bd.check_snapshot(bd.MarketSnapshot(**o["analyst"]), ctx) == []
    assert bd.check_quant(quant, ctx) == []
    assert bd.check_audit(bd.RegulatorAudit(**o["regulator"]), ctx, quant) == []
    assert bd.check_brief(bd.BoardBrief(**o["partner"]), ctx, quant) == []


def test_invented_profit_is_rejected(ctx, ref):
    q = dict(ref.outputs["quant"], expected_weekly_profit=ref.outputs["quant"]["expected_weekly_profit"] + 500)
    assert any("evaluate_plan returns" in e for e in bd.check_quant(bd.QuantPlan(**q), ctx))


def test_wrong_equity_in_audit_is_rejected(ctx, ref):
    quant = bd.QuantPlan(**ref.outputs["quant"])
    a = dict(ref.outputs["regulator"], plan_equity_ratio=0.9, equity_breach=False)
    errors = bd.check_audit(bd.RegulatorAudit(**a), ctx, quant)
    assert any("plan_equity_ratio" in e for e in errors) and any("equity_breach" in e for e in errors)


def test_partner_cannot_sign_a_plan_below_the_minimum(ctx, ref):
    """The policy guardrail of project brief 2.3: the Managing Partner must change the plan."""
    quant = bd.QuantPlan(**ref.outputs["quant"])
    p = json.loads(json.dumps(ref.outputs["partner"]))
    p["recommended_fleet_by_hub"] = quant.fleet_by_hub                 # just copies the Quant
    ev = bd.tool_evaluate_plan(ctx, quant.fleet_by_hub)
    p["recommended_total_fleet"], p["expected_weekly_profit"] = ev["total_fleet"], ev["total_profit"]
    p["sdg_audit"]["final_plan_equity"] = ev["plan_equity_ratio"]
    p["sdg_audit"]["recommendation_changed"] = False
    errors = bd.check_brief(bd.BoardBrief(**p), ctx, quant)
    assert any("< minimum" in e for e in errors)


def test_brief_must_report_the_configured_sdgs(ctx, ref):
    quant = bd.QuantPlan(**ref.outputs["quant"])
    p = json.loads(json.dumps(ref.outputs["partner"]))
    p["sdg_audit"]["goals"] = p["sdg_audit"]["goals"][:1] + [dict(p["sdg_audit"]["goals"][0], sdg=8)]
    assert any("exactly SDGs" in e for e in bd.check_brief(bd.BoardBrief(**p), ctx, quant))


def test_sdg_choice_is_a_switch():
    c = context(board_sdgs=(11, 16))
    brief = bd.DeterministicBoard().meet(c).brief
    assert {g.sdg for g in brief.sdg_audit.goals} == {11, 16}


# ------------------------------------------------------------ model wiring
def test_board_meets_before_weeks_1_5_9_and_directive_reaches_the_agent():
    m = AuraModel(Config(board=True))
    s = m.run()
    assert [r["tick"] for r in m.history if "board" in r] == [1, 5, 9]
    assert s["board"]["meetings"] == 3 and s["board"]["fallback_meetings"] == 0
    assert "board_directive" in m.observe("VeloGrid")["for_llm"]
    assert "board_directive" not in m.observe("MetroMove")["for_llm"]
    assert all("directive_gap" in r["firms"]["VeloGrid"] for r in m.history)
    assert BOARD_RULE in m.controllers["VeloGrid"].system


def test_board_off_changes_nothing_for_the_agent():
    m = AuraModel(Config(ticks=2))
    m.run()
    assert "board_directive" not in m.observe("VeloGrid")["for_llm"]
    assert BOARD_RULE not in m.controllers["VeloGrid"].system
    assert "board" not in m.summary()


def test_every_directive_respects_the_equity_minimum():
    m = AuraModel(Config(board=True, topology="small_world", seed=3))
    m.run()
    for r in m.history:
        if "board" in r:
            assert r["board"]["outputs"]["partner"]["sdg_audit"]["final_plan_equity"] >= m.cfg.equity_threshold


# ------------------------------------------------------------------ shock
def test_shock_changes_cost_and_cap_from_its_week():
    m = AuraModel(Config(shock_week=3, ticks=5, velogrid_controller="cournot"))
    s = m.run()
    assert [r.get("shock") is not None for r in m.history] == [False, False, True, False, False]
    assert m.cfg.city_fleet_cap == 1150 and m.costs["MetroMove"] == 22.0
    assert m.controllers["MetroMove"].cost == 22.0
    for r in m.history[2:]:
        assert r["regulator"]["city_total_fleet"] <= 1150 + 1e-6
    assert s["config"]["city_fleet_cap"] == 1400             # summary shows the initial settings
    assert s["shock"]["after"]["city_fleet_cap"] == 1150
