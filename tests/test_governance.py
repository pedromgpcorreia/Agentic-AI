"""Verification layer 1: regulator criteria, safeguards, guardrail and kill switch."""
import pytest

from aura import governance, market
from aura.config import Config


CFG = Config()
HUBS = [h.name for h in CFG.hubs]


def flat(q):
    return {h: float(q) for h in HUBS}


def test_city_cap_scales_both_firms():
    fleets = {"VeloGrid": flat(100), "MetroMove": flat(100)}      # 2000 > 1400
    s = governance.enforce_city_cap(fleets, CFG)
    assert s == pytest.approx(0.7)
    assert sum(fleets["VeloGrid"].values()) + sum(fleets["MetroMove"].values()) == pytest.approx(1400)


def test_city_cap_untouched_when_compliant():
    fleets = {"VeloGrid": flat(50), "MetroMove": flat(50)}
    assert governance.enforce_city_cap(fleets, CFG) == 1.0


def test_clip_limits_change_and_repairs_bad_values():
    prev = flat(100)
    proposed = flat(100) | {"Trindade": 500, "Aliados": -3, "Boavista": "lots"}
    proposed.pop("Gaia")
    plan, notes = governance.clip_decision(proposed, prev, CFG)
    assert plan["Trindade"] == pytest.approx(140)     # +40% max
    assert plan["Aliados"] == pytest.approx(60)       # negative -> 0 -> clipped to -40%
    assert plan["Boavista"] == 100 and plan["Gaia"] == 100   # invalid / missing keep previous
    assert len(notes) >= 4


def test_clip_respects_firm_budget():
    plan, notes = governance.clip_decision(flat(130), flat(100), CFG)   # 1300 > 1000
    assert sum(plan.values()) == pytest.approx(CFG.firm_max_fleet)


def test_guardrail_restores_minimum_equity_and_keeps_total():
    plan = {h.name: (120.0 if h.district == "core" else 40.0) for h in CFG.hubs}
    assert market.equity_ratio(plan, CFG) < CFG.equity_threshold
    new, msg = governance.equity_guardrail(plan, CFG)
    assert msg is not None
    assert market.equity_ratio(new, CFG) == pytest.approx(CFG.equity_threshold)
    assert sum(new.values()) == pytest.approx(sum(plan.values()))


def test_guardrail_silent_when_equitable():
    plan = {h.name: h.population for h in CFG.hubs}   # same vehicles per resident everywhere
    new, msg = governance.equity_guardrail(plan, CFG)
    assert msg is None and new == plan


def test_kill_switch_needs_consecutive_strikes():
    ks = governance.KillSwitch(CFG)
    assert not ks.update(1, 50, 100)      # strike 1
    assert not ks.update(2, 95, 100)      # good tick resets
    assert not ks.update(3, 50, 100)
    assert not ks.update(4, 50, 100)
    assert ks.update(5, 50, 100)          # third strike in a row -> ejected
    assert ks.ejected_at == 5


def test_kill_switch_can_be_disabled():
    ks = governance.KillSwitch(CFG.with_(kill_switch=False))
    assert not any(ks.update(t, 0, 100) for t in range(10))
