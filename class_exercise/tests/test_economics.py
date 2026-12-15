"""Testes da matemática (sem LLM): uv run pytest"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import economics as eco  # noqa: E402

A, B, C1, C2, CAP, THR = 140, 0.05, 35, 45, 1400, 750


def test_base_cournot_matches_guide():
    r = eco.cournot_equilibrium(A, B, C1, C2)
    assert r["q1_entrant_optimal"] == pytest.approx(766.67, abs=0.01)
    assert r["q2_incumbent_optimal"] == pytest.approx(566.67, abs=0.01)
    assert r["equilibrium_price_eur"] == pytest.approx(73.33, abs=0.01)


def test_threshold_cliff():
    q2 = (A - 2 * C2 + C1) / (3 * B)
    cournot = eco.regulated_profit((A - 2 * C1 + C2) / (3 * B), q2, A, B, C1, CAP, THR)
    at_750 = eco.regulated_profit(750, q2, A, B, C1, CAP, THR)
    assert cournot["social_discount_triggered"] is True
    assert at_750["social_discount_triggered"] is False
    assert at_750["adjusted_monthly_profit_eur"] > cournot["adjusted_monthly_profit_eur"]


def test_best_regulated_fleet_is_threshold():
    q2 = (A - 2 * C2 + C1) / (3 * B)
    best = eco.best_regulated_fleet(A, B, C1, q2, CAP, THR)
    assert best["best_q1"] == pytest.approx(750)
    assert best["best_monthly_profit_eur"] == pytest.approx(29375.0, abs=1)


def test_shock_shifts_equilibrium_and_cap_binds():
    base = eco.cournot_equilibrium(A, B, C1, C2)
    shock = eco.cournot_equilibrium(A, B, C1, 22)
    assert shock["q1_entrant_optimal"] < base["q1_entrant_optimal"]
    assert shock["q2_incumbent_optimal"] > base["q2_incumbent_optimal"]
    assert shock["total_fleet"] > 1150
    r = eco.regulated_profit(shock["q1_entrant_optimal"], shock["q2_incumbent_optimal"],
                             A, B, C1, 1150, THR)
    assert r["cap_binding"] is True
    assert r["effective_q1"] == pytest.approx(1150 - shock["q2_incumbent_optimal"], abs=0.01)


def test_invalid_slope():
    with pytest.raises(ValueError):
        eco.cournot_equilibrium(A, 0, C1, C2)
