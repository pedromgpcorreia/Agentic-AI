"""Testes dos guardrails com respostas reais dos agentes (gemma4:12b, 13/12/2026)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from guardrails import check_audit, check_quant  # noqa: E402
from schemas import MarketBrief, QuantitativeStrategy, RiskAudit  # noqa: E402


def brief(c2, cap):
    return MarketBrief(demand_intercept_a=140, demand_slope_b=0.05, entrant_marginal_cost=35,
                       incumbent_marginal_cost=c2, municipal_fleet_cap=cap,
                       discount_threshold=750, key_regulatory_notes=["x"])


BASE, SHOCK = brief(45, 1400), brief(22, 1150)


def audit(profit_cournot, profit_thr, q1_cournot, price_c, price_t, disc_c, cap_bind,
          best_q1, best_profit, cliff):
    return RiskAudit(
        compared_strategies=[
            dict(strategy="Unconstrained Cournot", fleet_q1=q1_cournot, effective_price_eur=price_c,
                 monthly_profit_eur=profit_cournot, social_discount_triggered=disc_c,
                 cap_binding=cap_bind),
            dict(strategy="Stay at threshold", fleet_q1=750.0, effective_price_eur=price_t,
                 monthly_profit_eur=profit_thr, social_discount_triggered=False,
                 cap_binding=cap_bind),
        ],
        constrained_optimal_q1=best_q1, constrained_optimal_profit=best_profit,
        threshold_cliff_detected=cliff, competitive_and_regulatory_risks=["a", "b"],
        data_gaps_or_assumptions=[], overall_risk_rating="HIGH",
    )


def test_quant_outputs_from_logs_pass():
    base = QuantitativeStrategy(recommended_fleet_q1=766.67, expected_incumbent_q2=566.67,
                                projected_market_price=73.33, projected_monthly_profit=29388.89,
                                regulatory_cap_violated=False, discount_threshold_exceeded=True,
                                rationale="")
    shock = QuantitativeStrategy(recommended_fleet_q1=613.33, expected_incumbent_q2=873.33,
                                 projected_market_price=65.67, projected_monthly_profit=18808.89,
                                 regulatory_cap_violated=True, discount_threshold_exceeded=False,
                                 rationale="")
    assert check_quant(base, BASE) == []
    assert check_quant(shock, SHOCK) == []


def test_quant_hallucinated_profit_rejected():
    bad = QuantitativeStrategy(recommended_fleet_q1=766.67, expected_incumbent_q2=566.67,
                               projected_market_price=73.33, projected_monthly_profit=30000,
                               regulatory_cap_violated=False, discount_threshold_exceeded=True,
                               rationale="")
    assert any("projected_monthly_profit" in e for e in check_quant(bad, BASE))


def test_critic_base_from_log_passes():
    a = audit(20955.43, 29374.88, 766.67, 62.33, 74.17, True, False, 750, 29374.88, True)
    assert check_audit(a, BASE, 566.67) == []


def test_critic_shock_from_log_rejected():
    # O Critic não chamou ferramentas: lucros inventados e "cliff" errado
    a = audit(13166.18, 13166.18, 613.33, 82.5, 82.5, False, True, 276.67, 13166.18, True)
    errors = check_audit(a, SHOCK, 873.33)
    assert len(errors) == 4
    assert any("threshold_cliff_detected should be False" in e for e in errors)


def test_critic_shock_correct_passes():
    a = audit(13141.82, 13141.82, 613.33, 82.5, 82.5, False, True, 276.67, 13141.82, False)
    assert check_audit(a, SHOCK, 873.33) == []


def test_parse_model_reads_raw_when_pydantic_empty():
    from types import SimpleNamespace
    from guardrails import parse_model
    raw = ('```json\n{"recommended_fleet_q1": 766.67, "expected_incumbent_q2": 566.67, '
           '"projected_market_price": 73.33, "projected_monthly_profit": 29388.89, '
           '"regulatory_cap_violated": false, "discount_threshold_exceeded": true, '
           '"rationale": "x"}\n```')
    out = SimpleNamespace(pydantic=None, raw=raw)
    q = parse_model(out, QuantitativeStrategy)
    assert q is not None and q.recommended_fleet_q1 == 766.67
    assert check_quant(q, BASE) == []
    assert parse_model(SimpleNamespace(pydantic=None, raw="not json"), QuantitativeStrategy) is None
