"""
Deterministic economics (never computed by the LLM).  [D6]

Each hub v is a Cournot duopoly market with linear inverse demand
    P_v = a_v - b * (q1_v + q2_v)
and constant marginal costs c1 (VeloGrid) and c2 (MetroMove).

Commuter behaviour enters through utilisation u_iv in [0, 1]: a vehicle that
nobody rides earns nothing. Firm profit at a hub is
    profit_iv = (P_v * d_i * u_iv - c_i) * q_iv
where d_i = 1 - 15% if the firm's total fleet exceeds the discount threshold.
With u = 1 and no discount this is exactly the class Cournot model.
"""
from .config import Config


# ---------------------------------------------------------------- Cournot ----
def inverse_demand(a: float, b: float, total_q: float) -> float:
    return max(0.0, a - b * total_q)


def best_response(a: float, b: float, c_own: float, q_rival: float) -> float:
    """Profit-maximising fleet given the rival's fleet: (a - c - b*q_j) / (2b)."""
    return max(0.0, (a - c_own - b * q_rival) / (2.0 * b))


def nash_equilibrium(a: float, b: float, c1: float, c2: float) -> tuple[float, float]:
    """Analytical asymmetric Cournot-Nash quantities (class formula)."""
    q1 = max(0.0, (a - 2 * c1 + c2) / (3 * b))
    q2 = max(0.0, (a - 2 * c2 + c1) / (3 * b))
    return q1, q2


def hub_profit(a: float, b: float, c_own: float, q_own: float, q_rival: float,
               utilisation: float = 1.0, discount: float = 0.0) -> float:
    price = inverse_demand(a, b, q_own + q_rival)
    return (price * (1 - discount) * utilisation - c_own) * q_own


def consumer_surplus(b: float, total_q: float) -> float:
    """Triangle under linear demand: 0.5 * b * Q^2."""
    return 0.5 * b * total_q ** 2


# ------------------------------------------------------ regulator metrics ----
def hhi(q1: float, q2: float) -> float:
    """Herfindahl-Hirschman index of fleet shares at a hub (0-10000)."""
    total = q1 + q2
    if total <= 0:
        return 0.0
    return 10000.0 * ((q1 / total) ** 2 + (q2 / total) ** 2)


def equity_ratio(fleet: dict[str, float], cfg: Config) -> float:
    """Peripheral Access Equity Ratio [D11]:
    (vehicles per 1000 residents in periphery hubs) / (same in core hubs).
    1.0 = equal access; below cfg.equity_threshold the SDG guardrail fires."""
    core_q = sum(fleet[h.name] for h in cfg.hubs if h.district == "core")
    core_p = sum(h.population for h in cfg.hubs if h.district == "core")
    per_q = sum(fleet[h.name] for h in cfg.hubs if h.district == "periphery")
    per_p = sum(h.population for h in cfg.hubs if h.district == "periphery")
    if core_q <= 0:
        return float("inf") if per_q > 0 else 1.0
    return (per_q / per_p) / (core_q / core_p)


def discount_rate(total_fleet: float, cfg: Config) -> float:
    return cfg.social_discount if total_fleet > cfg.discount_threshold else 0.0


def evaluate_plan(plan: dict[str, float], rival: dict[str, float], demand_a: dict[str, float],
                  c_own: float, cfg: Config) -> dict:
    """What-if tool: profit of a fleet plan if the rival keeps its fleet and every
    vehicle is used (u=1). Used by the LLM agent and by the kill switch."""
    total = sum(plan.values())
    disc = discount_rate(total, cfg)
    per_hub = {}
    for h, q in plan.items():
        a = demand_a[h]
        per_hub[h] = {
            "price": round(inverse_demand(a, cfg.demand_slope_b, q + rival[h]), 2),
            "profit": round(hub_profit(a, cfg.demand_slope_b, c_own, q, rival[h], 1.0, disc), 1),
        }
    return {
        "total_fleet": round(total, 1),
        "social_discount_applies": disc > 0,
        "total_profit": round(sum(v["profit"] for v in per_hub.values()), 1),
        "equity_ratio": round(equity_ratio(plan, cfg), 3),
        "city_cap_ok": total + sum(rival.values()) <= cfg.city_fleet_cap,
        "per_hub": per_hub,
    }


def best_response_plan(rival: dict[str, float], demand_a: dict[str, float], c_own: float,
                       cfg: Config) -> dict[str, float]:
    """Hub-by-hub best response (the 'rational rule' benchmark)."""
    return {h: best_response(demand_a[h], cfg.demand_slope_b, c_own, rival[h]) for h in rival}


def capped_best_response_plan(rival: dict[str, float], demand_a: dict[str, float], c_own: float,
                              cfg: Config) -> dict[str, float]:
    """[D21] The rational rule that also knows the 15% fare-cut rule: the hub-by-hub best
    response, or the same split scaled down to the threshold, whichever earns more."""
    br = best_response_plan(rival, demand_a, c_own, cfg)
    total = sum(br.values())
    if total <= cfg.discount_threshold:
        return br
    s = cfg.discount_threshold * (1 - 1e-9) / total     # strictly at/below the threshold
    capped = {h: q * s for h, q in br.items()}
    profit = lambda plan: evaluate_plan(plan, rival, demand_a, c_own, cfg)["total_profit"]
    return capped if profit(capped) > profit(br) else br
