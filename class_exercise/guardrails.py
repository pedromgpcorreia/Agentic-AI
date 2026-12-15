"""
guardrails.py — verificação determinística dos números que os agentes entregam.

Problema observado: no cenário de choque, o Risk Critic respondeu sem chamar
nenhuma ferramenta e inventou lucros. Um prompt a dizer "usa as ferramentas"
não chega; por isso, quando o agente entrega o JSON, o Python recalcula os
números com as mesmas funções das ferramentas (economics.py). Se não baterem,
o CrewAI rejeita a resposta e o agente tem de repetir, com o erro explicado.
"""
import economics as eco


def parse_model(output, schema):
    """
    Devolve o objeto Pydantic da resposta de uma tarefa. Nesta versão do CrewAI o
    guardrail corre antes de .pydantic ser preenchido, por isso, se estiver vazio,
    lê-se o JSON diretamente do texto (.raw), ignorando ```json e texto à volta.
    """
    if output is None:
        return None
    obj = getattr(output, "pydantic", None)
    if isinstance(obj, schema):
        return obj
    raw = getattr(output, "raw", "") or ""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return schema.model_validate_json(raw[start:end + 1])
    except Exception:
        return None


def _close(value: float, reference: float, rel: float = 0.001, abs_tol: float = 0.5) -> bool:
    # 0,1% de tolerância cobre arredondamentos (ex.: q2 = 566.67 em vez de 566.666...)
    return abs(value - reference) <= max(abs_tol, rel * abs(reference))


def _params(brief) -> dict:
    return dict(a=brief.demand_intercept_a, b=brief.demand_slope_b,
                c1=brief.entrant_marginal_cost)


def check_quant(quant, brief) -> list[str]:
    """Erros do QuantitativeStrategy face ao cournot_equilibrium_solver."""
    p = _params(brief)
    ref = eco.cournot_equilibrium(p["a"], p["b"], p["c1"], brief.incumbent_marginal_cost)
    errors = []
    for field, key in [
        ("recommended_fleet_q1", "q1_entrant_optimal"),
        ("expected_incumbent_q2", "q2_incumbent_optimal"),
        ("projected_market_price", "equilibrium_price_eur"),
        ("projected_monthly_profit", "entrant_monthly_profit_eur"),
    ]:
        got = getattr(quant, field)
        if not _close(got, ref[key]):
            errors.append(f"{field}={got}, but cournot_equilibrium_solver returns {ref[key]}")
    cap_violated = ref["total_fleet"] > brief.municipal_fleet_cap
    if quant.regulatory_cap_violated != cap_violated:
        errors.append(f"regulatory_cap_violated should be {cap_violated} "
                      f"(total fleet {ref['total_fleet']} vs cap {brief.municipal_fleet_cap})")
    over = ref["q1_entrant_optimal"] > brief.discount_threshold
    if quant.discount_threshold_exceeded != over:
        errors.append(f"discount_threshold_exceeded should be {over}")
    return errors


def check_audit(audit, brief, q2: float) -> list[str]:
    """Erros do RiskAudit face ao regulatory_and_retaliation_simulator e ao best_regulated_fleet_finder."""
    p = _params(brief)
    cap, thr = brief.municipal_fleet_cap, brief.discount_threshold
    errors = []
    for s in audit.compared_strategies:
        ref = eco.regulated_profit(s.fleet_q1, q2, p["a"], p["b"], p["c1"], cap, thr)
        tag = f"strategy '{s.strategy}' (q1={s.fleet_q1}, q2={q2})"
        if not _close(s.monthly_profit_eur, ref["adjusted_monthly_profit_eur"]):
            errors.append(f"{tag}: monthly_profit_eur={s.monthly_profit_eur}, but "
                          f"regulatory_and_retaliation_simulator returns "
                          f"{ref['adjusted_monthly_profit_eur']}")
        if not _close(s.effective_price_eur, ref["effective_price_eur"], abs_tol=0.05):
            errors.append(f"{tag}: effective_price_eur={s.effective_price_eur}, but the "
                          f"simulator returns {ref['effective_price_eur']}")
        if s.social_discount_triggered != ref["social_discount_triggered"]:
            errors.append(f"{tag}: social_discount_triggered should be "
                          f"{ref['social_discount_triggered']}")
        if s.cap_binding != ref["cap_binding"]:
            errors.append(f"{tag}: cap_binding should be {ref['cap_binding']}")

    best = eco.best_regulated_fleet(p["a"], p["b"], p["c1"], q2, cap, thr)
    if not _close(audit.constrained_optimal_q1, best["best_q1"], abs_tol=1.0):
        errors.append(f"constrained_optimal_q1={audit.constrained_optimal_q1}, but "
                      f"best_regulated_fleet_finder returns {best['best_q1']}")
    if not _close(audit.constrained_optimal_profit, best["best_monthly_profit_eur"]):
        errors.append(f"constrained_optimal_profit={audit.constrained_optimal_profit}, but "
                      f"best_regulated_fleet_finder returns {best['best_monthly_profit_eur']}")

    # "Cliff": passar o limiar dá MENOS lucro do que ficar exatamente nele.
    at_thr = eco.regulated_profit(thr, q2, p["a"], p["b"], p["c1"], cap, thr)
    above = eco.regulated_profit(thr + 1, q2, p["a"], p["b"], p["c1"], cap, thr)
    cliff = (above["social_discount_triggered"]
             and above["adjusted_monthly_profit_eur"] < at_thr["adjusted_monthly_profit_eur"])
    if audit.threshold_cliff_detected != cliff:
        errors.append(f"threshold_cliff_detected should be {cliff}: with q2={q2}, q1={thr} earns "
                      f"{at_thr['adjusted_monthly_profit_eur']} and q1={thr + 1} earns "
                      f"{above['adjusted_monthly_profit_eur']} (discount triggered: "
                      f"{above['social_discount_triggered']})")
    return errors


FEEDBACK = (
    "REJECTED by the numeric guardrail: some numbers do not match the deterministic tools. "
    "Do not compute anything yourself. Call the tools again and copy their outputs exactly.\n"
)
