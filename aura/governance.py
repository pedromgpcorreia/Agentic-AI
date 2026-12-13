"""
Governance layer: regulator criteria, safeguards and the SDG guardrail.  [D10, D11, D12]

Everything here is deterministic Python. The LLM can be told about these rules,
but it can never switch them off.
"""
from dataclasses import dataclass, field

from . import market
from .config import Config


# ============================================================ regulator [D10]
@dataclass
class RegulatorReport:
    tick: int
    city_total_fleet: float
    city_cap_breached: bool
    cap_scaling_applied: float              # 1.0 = no scaling
    dominance_hubs: list[str] = field(default_factory=list)   # HHI above threshold
    predatory_hubs: list[str] = field(default_factory=list)   # price below a large firm's cost at a central hub
    equity_ratio_market: float = 0.0
    equity_ratio_velogrid: float = 0.0
    equity_breach: bool = False
    social_discount: dict[str, bool] = field(default_factory=dict)

    def flags(self) -> list[str]:
        out = []
        if self.city_cap_breached:
            out.append(f"city cap exceeded -> fleets scaled by {self.cap_scaling_applied:.2f}")
        if self.dominance_hubs:
            out.append("dominance (HHI) at " + ", ".join(self.dominance_hubs))
        if self.predatory_hubs:
            out.append("possible predatory pricing at " + ", ".join(self.predatory_hubs))
        if self.equity_breach:
            out.append(f"peripheral equity ratio {self.equity_ratio_market:.2f} below minimum")
        return out


def enforce_city_cap(fleets: dict[str, dict[str, float]], cfg: Config) -> float:
    """If both firms together exceed the city cap, scale every fleet down
    proportionally (in place). Returns the scaling factor applied."""
    total = sum(sum(f.values()) for f in fleets.values())
    if total <= cfg.city_fleet_cap:
        return 1.0
    s = cfg.city_fleet_cap / total
    for f in fleets.values():
        for h in f:
            f[h] *= s
    return s


def audit(tick: int, fleets: dict[str, dict[str, float]], prices: dict[str, float],
          central_hubs: list[str], scaling: float, cfg: Config) -> RegulatorReport:
    v, m = fleets["VeloGrid"], fleets["MetroMove"]
    costs = {"VeloGrid": cfg.cost_velogrid, "MetroMove": cfg.cost_metromove}
    total_by_hub = {h: v[h] + m[h] for h in v}

    dominance = [h for h in v if market.hhi(v[h], m[h]) > cfg.hhi_dominance]
    predatory = []
    for h in central_hubs:
        for firm, f in fleets.items():
            share = f[h] / total_by_hub[h] if total_by_hub[h] > 0 else 0.0
            if share > 0.5 and prices[h] < costs[firm]:
                predatory.append(f"{h} ({firm})")

    eq_market = market.equity_ratio(total_by_hub, cfg)
    return RegulatorReport(
        tick=tick,
        city_total_fleet=round(sum(total_by_hub.values()), 1),
        city_cap_breached=scaling < 1.0,
        cap_scaling_applied=round(scaling, 3),
        dominance_hubs=dominance,
        predatory_hubs=predatory,
        equity_ratio_market=round(eq_market, 3),
        equity_ratio_velogrid=round(market.equity_ratio(v, cfg), 3),
        equity_breach=eq_market < cfg.equity_threshold,
        social_discount={f: sum(q.values()) > cfg.discount_threshold for f, q in fleets.items()},
    )


# ================================================== safeguards on decisions [D12]
def clip_decision(proposed: dict[str, float], previous: dict[str, float], cfg: Config) -> tuple[dict[str, float], list[str]]:
    """Make any proposed fleet plan admissible. Returns (plan, list of corrections).

    1. missing or non-numeric hubs keep the previous fleet
    2. negative fleets become 0
    3. a hub can change at most max(max_change_pct * previous, min_step) per tick
    4. the firm total cannot exceed firm_max_fleet (scaled down proportionally)
    """
    notes, plan = [], {}
    for h, prev in previous.items():
        q = proposed.get(h)
        try:
            q = float(q)
        except (TypeError, ValueError):
            notes.append(f"{h}: missing/invalid -> kept {prev:.0f}")
            q = prev
        if q < 0:
            notes.append(f"{h}: negative -> 0")
            q = 0.0
        max_step = max(cfg.max_change_pct * prev, cfg.min_step)
        lo, hi = max(0.0, prev - max_step), prev + max_step
        if not lo <= q <= hi:
            notes.append(f"{h}: {q:.0f} outside [{lo:.0f}, {hi:.0f}] -> clipped")
            q = min(max(q, lo), hi)
        plan[h] = q
    extra = set(proposed) - set(previous)
    if extra:
        notes.append(f"unknown hubs ignored: {sorted(extra)}")
    total = sum(plan.values())
    if total > cfg.firm_max_fleet:
        s = cfg.firm_max_fleet / total
        plan = {h: q * s for h, q in plan.items()}
        notes.append(f"total {total:.0f} above firm budget -> scaled by {s:.2f}")
    return plan, notes


# ===================================================== SDG guardrail [D11]
def equity_guardrail(plan: dict[str, float], cfg: Config) -> tuple[dict[str, float], str | None]:
    """Managing-Partner rule: if VeloGrid's Peripheral Access Equity Ratio is
    below the minimum, move vehicles from core to periphery hubs (total fleet
    unchanged) until the ratio equals the minimum.

    Solves (P + x)/popP = theta * (C - x)/popC for x, where C and P are the
    core and periphery fleets."""
    ratio = market.equity_ratio(plan, cfg)
    if ratio >= cfg.equity_threshold:
        return plan, None
    core = [h for h in cfg.hubs if h.district == "core"]
    peri = [h for h in cfg.hubs if h.district == "periphery"]
    C = sum(plan[h.name] for h in core)
    P = sum(plan[h.name] for h in peri)
    popC = sum(h.population for h in core)
    popP = sum(h.population for h in peri)
    theta = cfg.equity_threshold
    x = (theta * C * popP / popC - P) / (1 + theta * popP / popC)
    x = min(max(x, 0.0), C)
    new = dict(plan)
    for h in core:                                  # take proportionally to current core fleet
        new[h.name] -= x * plan[h.name] / C if C > 0 else 0.0
    for h in peri:                                  # give proportionally to population
        new[h.name] += x * h.population / popP
    msg = (f"equity ratio {ratio:.2f} < {theta:.2f}: moved {x:.0f} vehicles "
           f"from core to periphery (new ratio {market.equity_ratio(new, cfg):.2f})")
    return new, msg


# ===================================================== kill switch [D12]
class KillSwitch:
    """Escape capsule: if the LLM-run firm earns less than kill_ratio x what the
    Cournot best response would have earned, kill_patience ticks in a row,
    control is handed back to the Cournot rule for the rest of the run."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.strikes = 0
        self.ejected_at: int | None = None

    def update(self, tick: int, actual_profit: float, benchmark_profit: float) -> bool:
        if self.ejected_at is not None or not self.cfg.kill_switch:
            return self.ejected_at is not None
        bad = benchmark_profit > 0 and actual_profit < self.cfg.kill_ratio * benchmark_profit
        self.strikes = self.strikes + 1 if bad else 0
        if self.strikes >= self.cfg.kill_patience:
            self.ejected_at = tick
        return self.ejected_at is not None
