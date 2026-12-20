"""The what-if switch that makes the equity guardrail bind MetroMove too [D26] (no LLM calls)."""
from aura import market
from aura.config import Config
from aura.model import AuraModel

CFG = Config(velogrid_controller="cournot_capped", metromove_controller="cournot", seed=0)
TOL = 1e-3   # fleets are rounded to one decimal, so the guardrail can land at 0.59997 for a 0.60 floor


def _equity(model, firm, week):
    return market.equity_ratio({h: week["firms"][firm]["fleet"][h] for h in model.hubs}, model.cfg)


def test_switch_is_off_by_default_and_changes_nothing():
    assert CFG.guardrail_all_firms is False
    default, explicit = AuraModel(CFG), AuraModel(CFG.with_(guardrail_all_firms=False))
    a, b = default.run(), explicit.run()
    assert a["totals"]["MetroMove"]["cumulative_profit"] == b["totals"]["MetroMove"]["cumulative_profit"]
    assert all(r["firms"]["MetroMove"]["guardrail"] is None for r in default.history)


def test_both_firms_bound_bring_the_city_to_the_floor():
    m = AuraModel(CFG.with_(guardrail_all_firms=True))
    s = m.run()
    for week in m.history:
        assert _equity(m, "MetroMove", week) >= CFG.equity_threshold - TOL
        assert _equity(m, "VeloGrid", week) >= CFG.equity_threshold - TOL
    assert s["final_equity_ratio_market"] >= CFG.equity_threshold - TOL
    assert s["final_equity_ratio_market"] > AuraModel(CFG).run()["final_equity_ratio_market"]


def test_no_guardrail_wins_over_the_switch():
    m = AuraModel(CFG.with_(sdg_guardrail=False, guardrail_all_firms=True))
    m.run()
    assert all(r["firms"][f]["guardrail"] is None for r in m.history for f in ("VeloGrid", "MetroMove"))
