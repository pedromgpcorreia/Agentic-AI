"""
economics.py — a matemática do Project Aura, em Python puro (sem CrewAI).

Fica separada de tools.py para poder ser testada com pytest sem chamar
nenhum LLM. Os agentes nunca fazem estas contas: pedem-nas às ferramentas
de tools.py, que chamam estas funções.

Modelo: duopólio de Cournot com procura inversa linear
    P = a - b * (q1 + q2)
q1 = VeloGrid (entrante, custo c1), q2 = MetroMove (incumbente, custo c2).
"""

DISCOUNT_RATE = 0.15  # desconto social obrigatório (Ordinance 2026-14)


def cournot_equilibrium(a: float, b: float, c1: float, c2: float) -> dict:
    """Equilíbrio de Nash-Cournot analítico, sem restrições regulatórias."""
    if b <= 0:
        raise ValueError("O declive b tem de ser estritamente positivo.")
    q1 = max(0.0, (a - 2 * c1 + c2) / (3 * b))
    q2 = max(0.0, (a - 2 * c2 + c1) / (3 * b))
    total = q1 + q2
    price = max(0.0, a - b * total)
    return {
        "q1_entrant_optimal": round(q1, 2),
        "q2_incumbent_optimal": round(q2, 2),
        "total_fleet": round(total, 2),
        "equilibrium_price_eur": round(price, 2),
        "entrant_monthly_profit_eur": round((price - c1) * q1, 2),
        "incumbent_monthly_profit_eur": round((price - c2) * q2, 2),
    }


def regulated_profit(
    q1: float,
    q2: float,
    a: float,
    b: float,
    c1: float,
    fleet_cap: float,
    discount_threshold: float,
    discount_rate: float = DISCOUNT_RATE,
) -> dict:
    """
    Lucro da VeloGrid para uma frota q1, mantendo a frota do rival q2 fixa, com:
      1) teto municipal: se q1 + q2 > fleet_cap, a VeloGrid fica com fleet_cap - q2;
      2) desconto obrigatório de discount_rate se a frota efetiva passar o limiar.
    """
    if b <= 0:
        raise ValueError("O declive b tem de ser estritamente positivo.")
    effective_q1 = min(q1, max(0.0, fleet_cap - q2))
    raw_price = max(0.0, a - b * (effective_q1 + q2))
    discount = effective_q1 > discount_threshold
    price = raw_price * (1 - discount_rate) if discount else raw_price
    return {
        "requested_q1": round(q1, 2),
        "effective_q1": round(effective_q1, 2),
        "q2_assumed": round(q2, 2),
        "cap_binding": (q1 + q2) > fleet_cap,
        "social_discount_triggered": discount,
        "effective_price_eur": round(price, 2),
        "adjusted_monthly_profit_eur": round((price - c1) * effective_q1, 2),
    }


def best_regulated_fleet(
    a: float,
    b: float,
    c1: float,
    q2: float,
    fleet_cap: float,
    discount_threshold: float,
    discount_rate: float = DISCOUNT_RATE,
    step: float = 1.0,
) -> dict:
    """
    Melhor resposta da VeloGrid à frota q2 do rival, respeitando o teto e o
    desconto. Procura em grelha (passo `step`) e testa também os pontos exatos
    que interessam: o limiar do desconto e a frota máxima permitida pelo teto.
    """
    if b <= 0 or step <= 0:
        raise ValueError("b e step têm de ser estritamente positivos.")
    max_q1 = max(0.0, fleet_cap - q2)

    candidates = {round(i * step, 6) for i in range(int(max_q1 / step) + 1)}
    candidates |= {max_q1, min(discount_threshold, max_q1)}

    def profit(q: float) -> float:
        return regulated_profit(q, q2, a, b, c1, fleet_cap, discount_threshold,
                                discount_rate)["adjusted_monthly_profit_eur"]

    best_q1 = max(sorted(candidates), key=profit)
    best = regulated_profit(best_q1, q2, a, b, c1, fleet_cap, discount_threshold,
                            discount_rate)
    return {
        "best_q1": round(best_q1, 2),
        "best_monthly_profit_eur": best["adjusted_monthly_profit_eur"],
        "price_at_best_eur": best["effective_price_eur"],
        "social_discount_triggered": best["social_discount_triggered"],
        "max_q1_allowed_by_cap": round(max_q1, 2),
        "q2_assumed": round(q2, 2),
    }
