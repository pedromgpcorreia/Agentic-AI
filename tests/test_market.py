"""Verification layer 1: deterministic economics against known answers."""
import pytest

from aura import market
from aura.config import Config, Hub


def test_class_baseline_nash():
    # Project Aura class numbers: a=140, b=0.05, c1=35, c2=45 -> q1*=766.67, q2*=566.67
    q1, q2 = market.nash_equilibrium(140, 0.05, 35, 45)
    assert q1 == pytest.approx(766.67, abs=0.01)
    assert q2 == pytest.approx(566.67, abs=0.01)
    assert market.inverse_demand(140, 0.05, q1 + q2) == pytest.approx(73.33, abs=0.01)


def test_ten_identical_hubs_reproduce_the_class_market():
    # [D6] b per hub = 10 x class b: ten identical hubs add up to the aggregate market
    q1, q2 = market.nash_equilibrium(140, 0.5, 35, 45)
    assert 10 * q1 == pytest.approx(766.67, abs=0.01)
    assert 10 * q2 == pytest.approx(566.67, abs=0.01)


def test_symmetric_textbook_case():
    q1, q2 = market.nash_equilibrium(100, 1, 10, 10)
    assert (q1, q2) == (pytest.approx(30), pytest.approx(30))
    assert market.hub_profit(100, 1, 10, 30, 30) == pytest.approx(900)


def test_best_response_at_nash_is_nash():
    q1, q2 = market.nash_equilibrium(150, 0.5, 35, 45)
    assert market.best_response(150, 0.5, 35, q2) == pytest.approx(q1)
    assert market.best_response(150, 0.5, 45, q1) == pytest.approx(q2)


def test_edge_cases_never_negative():
    assert market.inverse_demand(10, 1, 50) == 0.0          # demand exhausted
    assert market.best_response(30, 1, 40, 0) == 0.0         # cost above demand
    assert market.nash_equilibrium(0, 1, 10, 10) == (0.0, 0.0)


def test_unused_vehicles_lose_money():
    full = market.hub_profit(140, 0.5, 35, 50, 50, utilisation=1.0)
    half = market.hub_profit(140, 0.5, 35, 50, 50, utilisation=0.5)
    assert half < full


def test_hhi_bounds():
    assert market.hhi(50, 50) == pytest.approx(5000)
    assert market.hhi(100, 0) == pytest.approx(10000)
    assert market.hhi(0, 0) == 0.0


def test_equity_ratio():
    cfg = Config(hubs=(Hub("C", "core", 100, 10), Hub("M", "middle", 100, 10), Hub("P", "periphery", 100, 20)))
    # core: 20 vehicles / 10k residents = 2; periphery: 20 / 20k = 1  -> ratio 0.5
    assert market.equity_ratio({"C": 20, "M": 99, "P": 20}, cfg) == pytest.approx(0.5)


def test_social_discount_cliff():
    cfg = Config()
    assert market.discount_rate(750, cfg) == 0.0
    assert market.discount_rate(751, cfg) == cfg.social_discount


# ---------------------------------------------------------------- [D21]
def test_capped_best_response_respects_threshold_and_earns_more():
    from aura.config import Config
    from aura.model import AuraModel
    from aura import market
    cfg = Config(velogrid_controller="cournot")
    m = AuraModel(cfg)
    # a rival fleet at which the plain best response goes above the 750 threshold
    rival = {h: 0.75 * m.nash[h][1] for h in m.hubs}
    br = market.best_response_plan(rival, m.demand_a, cfg.cost_velogrid, cfg)
    assert sum(br.values()) > cfg.discount_threshold
    cap = market.capped_best_response_plan(rival, m.demand_a, cfg.cost_velogrid, cfg)
    assert sum(cap.values()) <= cfg.discount_threshold
    ev = lambda p: market.evaluate_plan(p, rival, m.demand_a, cfg.cost_velogrid, cfg)
    assert not ev(cap)["social_discount_applies"]
    assert ev(cap)["total_profit"] > ev(br)["total_profit"]


def test_capped_equals_plain_below_threshold():
    from aura.config import Config
    from aura.model import AuraModel
    from aura import market
    cfg = Config(velogrid_controller="cournot")
    m = AuraModel(cfg)
    rival = {h: 2.0 * m.nash[h][1] for h in m.hubs}          # big rival -> small best response
    br = market.best_response_plan(rival, m.demand_a, cfg.cost_velogrid, cfg)
    assert sum(br.values()) <= cfg.discount_threshold
    assert market.capped_best_response_plan(rival, m.demand_a, cfg.cost_velogrid, cfg) == br
