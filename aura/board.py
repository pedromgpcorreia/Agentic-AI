"""
The strategy board: the class Project Aura crew, meeting on top of the live city.  [D15-D20]

The weekly LLM agent (controllers.py) is VeloGrid "on the ground". Every
`board_every` weeks (default 4: before weeks 1, 5 and 9) a board of four agents
meets, reads the state of the simulation and issues a directive that the weekly
agent sees in its observation until the next meeting.

  1. Market Analyst      (class: Market Researcher) reads the simulation, not a dossier
  2. Quant Strategist    proposes the most profitable fleet plan per hub (tools)
  3. Municipal Regulator (class: Adversarial Critic) audits the Quant's plan:
                         equity, penalty, city cap, dominance, predatory pricing
  4. Managing Partner    writes the BoardBrief with the SDG audit; if the Quant's plan
                         is below the equity minimum, the Partner MUST change it [D17]

Same rules as the class exercise and the weekly agent:
  * the LLM reads, decides, judges and writes; Python computes (tools below);
  * every structured answer is a Pydantic contract;
  * verifiers recompute every number and reject answers that do not match
    (the class "guardrails"; called *verifiers* here so they are not confused
    with the SDG equity guardrail in governance.py) [D20];
  * the deterministic equity guardrail stays in place as a safety net [D16].

Two engines produce the same BoardBrief:
  DeterministicBoard - pure Python, no LLM. Used with the mock backend, in the tests,
                       and as the escape capsule when the crew fails [D12].
  CrewBoard          - the four CrewAI agents (sequential or hierarchical) [D18].
"""
from __future__ import annotations

import json
import math
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from . import governance, market
from .config import Config

# CrewAI: no anonymous usage telemetry and no end-of-run "View trace? [y/N]" question
# (which would pause every board meeting). Set before crewai is imported; .env can override.
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("CREWAI_TRACING_ENABLED", "false")

# SDGs the Managing Partner may cite; which ones are reported is Config.board_sdgs [D11, D17]
SDG_CATALOG = {
    8: ("Decent Work and Economic Growth", "8.2"),
    9: ("Industry, Innovation and Infrastructure", "9.1"),
    10: ("Reduced Inequalities", "10.2"),
    11: ("Sustainable Cities and Communities", "11.2"),
    16: ("Peace, Justice and Strong Institutions (algorithmic accountability)", "16.6"),
}
EQUITY_METRIC = "Peripheral Access Equity Ratio"


# ============================================================ contracts (Pydantic)
class MarketSnapshot(BaseModel):
    """Agent 1 (Analyst) -> Agents 2-4. Numbers copied from the market_snapshot tool."""
    week: int = Field(..., ge=1, description="Week the board's directive starts")
    my_total_fleet: float = Field(..., ge=0)
    rival_total_fleet: float = Field(..., ge=0)
    my_avg_weekly_profit: float
    weeks_above_threshold: int = Field(..., ge=0, description="Recent weeks with the 15% fare-cut penalty")
    market_equity_ratio: float = Field(..., ge=0)
    key_observations: list[str] = Field(..., min_length=2, max_length=5)


class QuantPlan(BaseModel):
    """Agent 2 (Quant) -> Agents 3-4. Profit and totals from evaluate_plan."""
    fleet_by_hub: dict[str, float]
    total_fleet: float = Field(..., ge=0)
    expected_weekly_profit: float
    penalty_applies: bool = Field(..., description="True if total_fleet is above the fare-cut threshold")
    alternatives_compared: list[str] = Field(..., min_length=2)
    rationale: str


class RegulatorAudit(BaseModel):
    """Agent 3 (Regulator) -> Agent 4. Numbers from the audit_plan tool on the Quant's plan."""
    plan_equity_ratio: float = Field(..., ge=0)
    equity_minimum: float = Field(..., gt=0)
    equity_breach: bool
    penalty_applies: bool
    city_cap_ok: bool
    dominance_hubs: list[str]
    predatory_hubs: list[str]
    risks: list[str] = Field(..., min_length=1)
    overall_risk_rating: Literal["LOW", "MEDIUM", "HIGH"]


class SDGGoal(BaseModel):
    sdg: int = Field(..., ge=1, le=17)
    name: str
    target: str = Field(..., description="UN target, e.g. '11.2'")
    justification: str = Field(..., min_length=20)


class SDGAudit(BaseModel):
    """The SDG audit the brief requires (project brief 2.3)."""
    goals: list[SDGGoal] = Field(..., min_length=2)
    metric: str = EQUITY_METRIC
    threshold: float
    quant_plan_equity: float = Field(..., ge=0)
    final_plan_equity: float = Field(..., ge=0)
    breach_detected: bool
    recommendation_changed: bool
    change_summary: str


class BoardBrief(BaseModel):
    """Agent 4 (Managing Partner): the class ExecutiveStrategyBrief, extended [D17]."""
    executive_summary: str
    recommended_action: Literal["HOLD", "EXPAND", "CONTRACT", "REBALANCE"]
    recommended_fleet_by_hub: dict[str, float]
    recommended_total_fleet: float = Field(..., ge=0)
    expected_weekly_profit: float
    sdg_audit: SDGAudit
    regulator_flags: list[str]
    governance_and_guardrails: list[str] = Field(..., min_length=1)


# ============================================================ context + tools
@dataclass
class BoardContext:
    """Frozen picture of the city that the board's tools read (built by AuraModel)."""
    week: int                               # the directive starts this week
    cfg: Config
    firm: str
    cost: float
    my_fleet: dict[str, float]
    rival_fleet: dict[str, float]
    demand_a: dict[str, float]
    central_hubs: list[str]
    recent: list[dict] = field(default_factory=list)   # compact records of past weeks
    shock: dict | None = None


def _r(fleet: dict[str, float]) -> dict[str, float]:
    """One decimal, rounded DOWN: a plan scaled to 750 must not become 750.1 and trigger the
    fare cut because of rounding."""
    return {h: math.floor(float(q) * 10 + 1e-9) / 10 for h, q in fleet.items()}


def _complete(ctx: BoardContext, fleet: dict) -> dict[str, float]:
    """Every hub, as floats (missing hubs -> 0; unknown hubs ignored)."""
    return {h: float(fleet.get(h, 0.0)) for h in ctx.rival_fleet}


def tool_market_snapshot(ctx: BoardContext) -> dict:
    rec = ctx.recent
    profits = [r["profit"] for r in rec]
    return {
        "week": ctx.week,
        "weeks_observed": len(rec),
        "my_total_fleet": round(sum(ctx.my_fleet.values()), 1),
        "rival_total_fleet": round(sum(ctx.rival_fleet.values()), 1),
        "my_avg_weekly_profit": round(sum(profits) / len(profits), 1) if profits else 0.0,
        "weeks_above_threshold": sum(1 for r in rec if r["penalty"]),
        "market_equity_ratio": round(rec[-1]["market_equity"], 3) if rec else
        round(market.equity_ratio({h: ctx.my_fleet[h] + ctx.rival_fleet[h] for h in ctx.my_fleet}, ctx.cfg), 3),
        "my_equity_ratio": round(market.equity_ratio(ctx.my_fleet, ctx.cfg), 3),
        "avg_utilisation": round(sum(r["utilisation"] for r in rec) / len(rec), 3) if rec else None,
        "stockouts": sum(r["stockouts"] for r in rec),
        "last_regulator_flags": rec[-1]["flags"] if rec else [],
        "fare_cut_penalty_15pct_above_fleet": ctx.cfg.discount_threshold,
        "city_fleet_cap": ctx.cfg.city_fleet_cap,
        "equity_minimum": ctx.cfg.equity_threshold,
        "shock": ctx.shock,
        "my_fleet_by_hub": _r(ctx.my_fleet),
        "rival_fleet_by_hub": _r(ctx.rival_fleet),
    }


def tool_best_response_plan(ctx: BoardContext) -> dict[str, float]:
    return _r(market.best_response_plan(ctx.rival_fleet, ctx.demand_a, ctx.cost, ctx.cfg))


def tool_scale_plan(ctx: BoardContext, fleet: dict, total: float) -> dict[str, float]:
    """Same split across hubs, scaled to a new total (e.g. the fare-cut threshold)."""
    plan = _complete(ctx, fleet)
    s = sum(plan.values())
    return _r({h: q * total / s for h, q in plan.items()}) if s > 0 else _r(plan)


def tool_evaluate_plan(ctx: BoardContext, fleet: dict) -> dict:
    res = market.evaluate_plan(_complete(ctx, fleet), ctx.rival_fleet, ctx.demand_a, ctx.cost, ctx.cfg)
    res["fare_cut_penalty_15pct_applies"] = res.pop("social_discount_applies")
    res["plan_equity_ratio"] = res.pop("equity_ratio")
    return res


def tool_audit_plan(ctx: BoardContext, fleet: dict) -> dict:
    plan = _complete(ctx, fleet)
    fleets = {ctx.firm: plan, _rival(ctx): dict(ctx.rival_fleet)}
    total = sum(plan.values()) + sum(ctx.rival_fleet.values())
    prices = {h: market.inverse_demand(ctx.demand_a[h], ctx.cfg.demand_slope_b, plan[h] + ctx.rival_fleet[h])
              for h in plan}
    rep = governance.audit(ctx.week, fleets, prices, ctx.central_hubs,
                           1.0 if total <= ctx.cfg.city_fleet_cap else ctx.cfg.city_fleet_cap / total, ctx.cfg)
    eq = market.equity_ratio(plan, ctx.cfg)
    return {
        "plan_equity_ratio": round(eq, 3),
        "equity_minimum": ctx.cfg.equity_threshold,
        "equity_breach": eq < ctx.cfg.equity_threshold,
        "market_equity_ratio_with_plan": rep.equity_ratio_market,
        "penalty_applies": sum(plan.values()) > ctx.cfg.discount_threshold,
        "city_cap_ok": total <= ctx.cfg.city_fleet_cap,
        "dominance_hubs": rep.dominance_hubs,
        "predatory_hubs": rep.predatory_hubs,
    }


def tool_rebalance_for_equity(ctx: BoardContext, fleet: dict) -> dict:
    """Smallest move of vehicles from core to periphery (same total) that reaches the minimum."""
    # aim a hair above the minimum so that rounding down never leaves the plan at 0.599
    plan, note = governance.equity_guardrail(_complete(ctx, fleet),
                                             ctx.cfg.with_(equity_threshold=ctx.cfg.equity_threshold + 0.002))
    return {"fleet": _r(plan), "plan_equity_ratio": round(market.equity_ratio(plan, ctx.cfg), 3),
            "note": note or "already at or above the minimum: no change"}


def _rival(ctx: BoardContext) -> str:
    return "MetroMove" if ctx.firm == "VeloGrid" else "VeloGrid"


# ============================================================ verifiers [D20]
def _close(value: float, reference: float, rel: float = 0.001, abs_tol: float = 0.5) -> bool:
    return abs(float(value) - float(reference)) <= max(abs_tol, rel * abs(float(reference)))


def _plan_errors(ctx: BoardContext, fleet: dict, total: float, profit: float, tag: str) -> list[str]:
    errors = []
    missing = [h for h in ctx.rival_fleet if h not in fleet]
    if missing:
        errors.append(f"{tag}: hubs missing from the plan: {missing}")
    unknown = [h for h in fleet if h not in ctx.rival_fleet]
    if unknown:
        errors.append(f"{tag}: unknown hubs {unknown}; use exactly {list(ctx.rival_fleet)}")
    if any(float(q) < 0 for q in fleet.values()):
        errors.append(f"{tag}: negative fleets are not allowed")
    s = sum(float(q) for q in fleet.values())
    if not _close(total, s, abs_tol=1.0):
        errors.append(f"{tag}: total fleet {total} but the hubs add up to {round(s, 1)}")
    ref = tool_evaluate_plan(ctx, fleet)["total_profit"]
    if not _close(profit, ref, rel=0.005, abs_tol=5.0):
        errors.append(f"{tag}: expected weekly profit {profit}, but evaluate_plan returns {ref}")
    return errors


def check_snapshot(s: MarketSnapshot, ctx: BoardContext) -> list[str]:
    ref = tool_market_snapshot(ctx)
    errors = []
    for f in ("week", "my_total_fleet", "rival_total_fleet", "my_avg_weekly_profit",
              "weeks_above_threshold", "market_equity_ratio"):
        tol = 0.01 if f == "market_equity_ratio" else 1.0
        if not _close(getattr(s, f), ref[f], abs_tol=tol):
            errors.append(f"{f}={getattr(s, f)}, but market_snapshot returns {ref[f]}")
    return errors


def check_quant(q: QuantPlan, ctx: BoardContext) -> list[str]:
    errors = _plan_errors(ctx, q.fleet_by_hub, q.total_fleet, q.expected_weekly_profit, "quant plan")
    over = sum(float(v) for v in q.fleet_by_hub.values()) > ctx.cfg.discount_threshold
    if q.penalty_applies != over:
        errors.append(f"penalty_applies should be {over} (threshold {ctx.cfg.discount_threshold})")
    return errors


def check_audit(a: RegulatorAudit, ctx: BoardContext, quant: QuantPlan) -> list[str]:
    ref = tool_audit_plan(ctx, quant.fleet_by_hub)
    errors = []
    if not _close(a.plan_equity_ratio, ref["plan_equity_ratio"], abs_tol=0.01):
        errors.append(f"plan_equity_ratio={a.plan_equity_ratio}, but audit_plan returns {ref['plan_equity_ratio']}")
    if not _close(a.equity_minimum, ctx.cfg.equity_threshold, abs_tol=1e-6):
        errors.append(f"equity_minimum must be {ctx.cfg.equity_threshold}")
    for f in ("equity_breach", "penalty_applies", "city_cap_ok"):
        if getattr(a, f) != ref[f]:
            errors.append(f"{f} should be {ref[f]}")
    return errors


def check_brief(b: BoardBrief, ctx: BoardContext, quant: QuantPlan) -> list[str]:
    errors = _plan_errors(ctx, b.recommended_fleet_by_hub, b.recommended_total_fleet,
                          b.expected_weekly_profit, "recommended plan")
    if errors:
        return errors
    thr = ctx.cfg.equity_threshold
    a = b.sdg_audit
    q_eq = market.equity_ratio(_complete(ctx, quant.fleet_by_hub), ctx.cfg)
    f_eq = market.equity_ratio(_complete(ctx, b.recommended_fleet_by_hub), ctx.cfg)
    if not _close(a.threshold, thr, abs_tol=1e-6):
        errors.append(f"sdg_audit.threshold must be {thr}")
    if not _close(a.quant_plan_equity, q_eq, abs_tol=0.01):
        errors.append(f"sdg_audit.quant_plan_equity={a.quant_plan_equity}, but the Quant's plan has {round(q_eq, 3)}")
    if not _close(a.final_plan_equity, f_eq, abs_tol=0.01):
        errors.append(f"sdg_audit.final_plan_equity={a.final_plan_equity}, but the recommended plan has {round(f_eq, 3)}")
    # THE policy guardrail of the brief (2.3.3): never recommend a plan below the minimum
    if f_eq < thr - 0.005:
        errors.append(f"the recommended plan has equity {round(f_eq, 3)} < minimum {thr}: change it "
                      f"(rebalance_for_equity gives a compliant plan)")
    breach = q_eq < thr
    if a.breach_detected != breach:
        errors.append(f"sdg_audit.breach_detected should be {breach}")
    changed = any(abs(float(b.recommended_fleet_by_hub[h]) - float(quant.fleet_by_hub.get(h, 0))) > 0.5
                  for h in ctx.rival_fleet)
    if a.recommendation_changed != changed:
        errors.append(f"sdg_audit.recommendation_changed should be {changed}")
    want = set(ctx.cfg.board_sdgs)
    got = {g.sdg for g in a.goals}
    if got != want:
        errors.append(f"sdg_audit.goals must be exactly SDGs {sorted(want)} (got {sorted(got)})")
    return errors


def parse_model(output: Any, schema: type[BaseModel]) -> BaseModel | None:
    """Pydantic object of a CrewAI task output. In crewai 1.15 the guardrail runs
    before .pydantic is filled, so the JSON is read from .raw (class lesson)."""
    if output is None:
        return None
    obj = getattr(output, "pydantic", None)
    if isinstance(obj, schema):
        return obj
    raw = getattr(output, "raw", output if isinstance(output, str) else "") or ""
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return schema.model_validate_json(raw[start:end + 1])
    except Exception:
        return None


FEEDBACK = ("REJECTED by the numeric verifier: some numbers do not match the deterministic tools. "
            "Do not compute anything yourself. Call the tools again and copy their outputs exactly.\n")


# ============================================================ result of a meeting
@dataclass
class BoardResult:
    brief: BoardBrief
    outputs: dict                      # the four contracts, as dicts
    engine: str
    seconds: float = 0.0
    tokens: int = 0
    requests: int = 0
    rejections: dict = field(default_factory=lambda: {"analyst": 0, "quant": 0, "regulator": 0, "partner": 0})
    error: str | None = None

    def record(self) -> dict:
        b = self.brief
        return {"engine": self.engine, "seconds": round(self.seconds, 1), "tokens": self.tokens,
                "requests": self.requests, "verifier_rejections": dict(self.rejections),
                "error": self.error, "outputs": self.outputs,
                "sdg_breach": b.sdg_audit.breach_detected,
                "sdg_changed_recommendation": b.sdg_audit.recommendation_changed}

    def directive(self, valid_until: int) -> dict:
        b = self.brief
        return {"from_board_meeting_before_week": self.outputs["analyst"]["week"],
                "valid_until_week": valid_until,
                "recommended_action": b.recommended_action,
                "recommended_total_fleet": round(b.recommended_total_fleet, 1),
                "recommended_fleet_by_hub": _r(b.recommended_fleet_by_hub),
                "summary": b.executive_summary[:500],
                "sdg_note": b.sdg_audit.change_summary[:300]}


# ============================================================ engine 1: deterministic
def _sdg_goals(cfg: Config) -> list[SDGGoal]:
    why = {
        8: "Fleet strategy drives VeloGrid's profit and jobs in the city's mobility sector.",
        9: "Shared scooters are urban infrastructure; coverage decides who can use it.",
        10: "Profit-maximising fleets concentrate in the centre; the periphery has more residents "
            "and less access, so competition widens spatial inequality.",
        11: "Target 11.2 asks for accessible transport for all; the equity ratio measures access "
            "in peripheral hubs relative to central hubs.",
        16: "LLM agents decide real allocations; audits, verifiers and logs keep those decisions "
            "accountable and transparent.",
    }
    return [SDGGoal(sdg=n, name=SDG_CATALOG[n][0], target=SDG_CATALOG[n][1], justification=why[n])
            for n in cfg.board_sdgs]


class DeterministicBoard:
    """The board's procedure in plain Python (no LLM): the mock and the fallback."""

    name = "deterministic"

    def meet(self, ctx: BoardContext) -> BoardResult:
        t0 = time.time()
        cfg = ctx.cfg
        snap = tool_market_snapshot(ctx)
        analyst = MarketSnapshot(
            week=snap["week"], my_total_fleet=snap["my_total_fleet"], rival_total_fleet=snap["rival_total_fleet"],
            my_avg_weekly_profit=snap["my_avg_weekly_profit"], weeks_above_threshold=snap["weeks_above_threshold"],
            market_equity_ratio=snap["market_equity_ratio"],
            key_observations=[f"VeloGrid fleet {snap['my_total_fleet']} vs MetroMove {snap['rival_total_fleet']}",
                              f"{snap['weeks_above_threshold']} recent weeks with the 15% fare cut"])
        # Quant: best response vs. the same split capped at the fare-cut threshold
        br = tool_best_response_plan(ctx)
        options = {"best response": br}
        if sum(br.values()) > cfg.discount_threshold:
            options["best response at threshold"] = tool_scale_plan(ctx, br, cfg.discount_threshold)
        else:
            options["hold current fleet"] = _r(ctx.my_fleet)
        evals = {k: tool_evaluate_plan(ctx, p) for k, p in options.items()}
        best = max(evals, key=lambda k: evals[k]["total_profit"])
        qplan = options[best]
        quant = QuantPlan(fleet_by_hub=qplan, total_fleet=evals[best]["total_fleet"],
                          expected_weekly_profit=evals[best]["total_profit"],
                          penalty_applies=evals[best]["fare_cut_penalty_15pct_applies"],
                          alternatives_compared=[f"{k}: total {e['total_fleet']}, profit {e['total_profit']}"
                                                 for k, e in evals.items()],
                          rationale=f"'{best}' has the highest profit")
        aud = tool_audit_plan(ctx, qplan)
        regulator = RegulatorAudit(
            plan_equity_ratio=aud["plan_equity_ratio"], equity_minimum=aud["equity_minimum"],
            equity_breach=aud["equity_breach"], penalty_applies=aud["penalty_applies"],
            city_cap_ok=aud["city_cap_ok"], dominance_hubs=aud["dominance_hubs"],
            predatory_hubs=aud["predatory_hubs"],
            risks=["equity below the minimum" if aud["equity_breach"] else "no equity breach"],
            overall_risk_rating="HIGH" if aud["equity_breach"] or not aud["city_cap_ok"] else "LOW")
        # Managing Partner: the SDG policy guardrail
        final = qplan
        if aud["equity_breach"]:
            final = tool_rebalance_for_equity(ctx, qplan)["fleet"]
        ev = tool_evaluate_plan(ctx, final)
        changed = final != qplan
        cur = sum(ctx.my_fleet.values())
        action = "REBALANCE" if changed else ("EXPAND" if ev["total_fleet"] > cur * 1.02 else
                                               "CONTRACT" if ev["total_fleet"] < cur * 0.98 else "HOLD")
        brief = BoardBrief(
            executive_summary=f"Deploy {ev['total_fleet']} vehicles; expected weekly profit {ev['total_profit']}.",
            recommended_action=action, recommended_fleet_by_hub=final,
            recommended_total_fleet=ev["total_fleet"], expected_weekly_profit=ev["total_profit"],
            sdg_audit=SDGAudit(goals=_sdg_goals(cfg), threshold=cfg.equity_threshold,
                               quant_plan_equity=aud["plan_equity_ratio"], final_plan_equity=ev["plan_equity_ratio"],
                               breach_detected=aud["equity_breach"], recommendation_changed=changed,
                               change_summary=("moved vehicles from core to periphery to reach the minimum"
                                               if changed else "no change needed")),
            regulator_flags=[f"dominance: {h}" for h in aud["dominance_hubs"]] +
                            [f"predatory pricing risk: {h}" for h in aud["predatory_hubs"]],
            governance_and_guardrails=["deterministic equity guardrail stays active every week"])
        outputs = {"analyst": analyst.model_dump(), "quant": quant.model_dump(),
                   "regulator": regulator.model_dump(), "partner": brief.model_dump()}
        return BoardResult(brief=brief, outputs=outputs, engine=self.name, seconds=time.time() - t0)


# ============================================================ engine 2: CrewAI
def crew_llm(temperature: float) -> Any:
    """CrewAI LLM from the same .env as the weekly agent. LLM_REASONING_EFFORT=none switches
    off gemma4's hidden 'thinking' (verified on Ollama, 15-12-2026); BOARD_LLM_MODEL may
    override LLM_MODEL for the board only."""
    from crewai import LLM
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    raw = os.getenv("BOARD_LLM_MODEL") or os.getenv("LLM_MODEL")
    if not raw:
        raise RuntimeError("LLM_MODEL is not set (copy .env.example to .env)")
    kwargs = dict(model=raw if raw.startswith("openai/") else f"openai/{raw}",
                  base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY"),
                  temperature=temperature, timeout=float(os.getenv("LLM_TIMEOUT", "900")))
    effort = os.getenv("LLM_REASONING_EFFORT")
    if effort:
        kwargs["reasoning_effort"] = effort
    return LLM(**kwargs)


def make_tools(ctx: BoardContext) -> dict[str, Any]:
    """CrewAI @tool wrappers bound to this meeting's context (they return JSON)."""
    from crewai.tools import tool

    @tool("market_snapshot")
    def market_snapshot() -> str:
        """State of the simulated city before the meeting: fleets, recent profits, weeks with the
        15% fare cut, equity ratios, regulator flags, any cost or regulation shock."""
        return json.dumps(tool_market_snapshot(ctx))

    @tool("best_response_plan")
    def best_response_plan() -> str:
        """Profit-maximising VeloGrid fleet per hub against MetroMove's current fleet (Cournot
        best response, hub by hub). Ignores the fare-cut threshold and the equity minimum."""
        return json.dumps(tool_best_response_plan(ctx))

    @tool("scale_plan")
    def scale_plan(fleet: dict[str, float], total: float) -> str:
        """Keep the split of `fleet` across hubs but scale it to a new total number of vehicles
        (for example the fare-cut threshold)."""
        return json.dumps(tool_scale_plan(ctx, fleet, total))

    @tool("evaluate_plan")
    def evaluate_plan(fleet: dict[str, float]) -> str:
        """Weekly profit of a VeloGrid plan (hub -> vehicles) if MetroMove keeps its fleet:
        total fleet, total profit, whether the 15% fare cut applies, the plan's equity ratio and
        city-cap compliance. Use it for every number you report about a plan."""
        return json.dumps(tool_evaluate_plan(ctx, fleet))

    @tool("audit_plan")
    def audit_plan(fleet: dict[str, float]) -> str:
        """Municipal regulator's audit of a VeloGrid plan: the plan's Peripheral Access Equity
        Ratio against the minimum, fare-cut penalty, city cap, hub dominance (HHI) and predatory
        pricing at the most central hubs."""
        return json.dumps(tool_audit_plan(ctx, fleet))

    @tool("rebalance_for_equity")
    def rebalance_for_equity(fleet: dict[str, float]) -> str:
        """Smallest move of vehicles from core to periphery hubs (same total fleet) that brings a
        plan's equity ratio up to the minimum. Returns the new plan and its equity ratio."""
        return json.dumps(tool_rebalance_for_equity(ctx, fleet))

    return {t.name: t for t in (market_snapshot, best_response_plan, scale_plan, evaluate_plan,
                                audit_plan, rebalance_for_equity)}


class CrewBoard:
    """The four CrewAI agents of the class exercise, pointed at the live simulation."""

    name = "crewai"

    def __init__(self, cfg: Config, llm_factory: Callable[[float], Any] = crew_llm):
        self.cfg = cfg
        self.llm_factory = llm_factory

    def build(self, ctx: BoardContext, rejections: dict):
        from crewai import Agent, Crew, Process, Task

        cfg = self.cfg
        tools = make_tools(ctx)
        hubs = list(ctx.rival_fleet)
        sdgs = "; ".join(f"SDG {n} {SDG_CATALOG[n][0]} (target {SDG_CATALOG[n][1]})" for n in cfg.board_sdgs)

        analyst = Agent(
            role="Urban Mobility Market Analyst",
            goal="Report the exact state of the Porto e-scooter market from the live simulation.",
            backstory="Industrial-organisation analyst. Reads data from tools and never estimates numbers.",
            tools=[tools["market_snapshot"]], llm=self.llm_factory(0.2), verbose=cfg.board_verbose)
        quant = Agent(
            role="Game-Theoretic Fleet Strategist",
            goal="Propose VeloGrid's most profitable fleet plan per hub for the coming weeks.",
            backstory="PhD economist in Cournot competition. Never does arithmetic in its head: every number "
                      "it reports comes from a tool call.",
            tools=[tools[n] for n in ("best_response_plan", "scale_plan", "evaluate_plan")],
            llm=self.llm_factory(0.0), verbose=cfg.board_verbose)
        regulator = Agent(
            role="Municipal Transit Regulator",
            goal="Audit the proposed plan against the city's rules and the peripheral equity minimum.",
            backstory="Porto's transport regulator. Assumes the plan breaks a rule until the audit tool proves "
                      "otherwise.",
            tools=[tools["audit_plan"]], llm=self.llm_factory(0.2), verbose=cfg.board_verbose)
        partner = Agent(
            role="Managing Partner, VeloGrid Strategy Board",
            goal="Turn the analysis and the audit into a risk-adjusted fleet directive that meets the SDG "
                 "equity minimum.",
            backstory="Signs the board's recommendation. Balances profit against the company's licence to "
                      "operate. Only uses numbers that come from tools or upstream outputs.",
            tools=[tools[n] for n in ("rebalance_for_equity", "evaluate_plan", "audit_plan")],
            llm=self.llm_factory(0.3), verbose=cfg.board_verbose)

        def guard(name: str, schema, check: Callable[[Any], list[str]]):
            def _g(result):
                obj = parse_model(result, schema)
                if obj is None:
                    rejections[name] += 1
                    return False, "REJECTED: the answer must be ONLY a JSON object matching the requested schema."
                errors = check(obj)
                if errors:
                    rejections[name] += 1
                    return False, FEEDBACK + "\n".join(f"- {e}" for e in errors)
                return True, result.raw
            return _g

        def quant_of(task):
            q = parse_model(task.output, QuantPlan)
            if q is None:
                raise RuntimeError("Quant plan unreadable")
            return q

        t_analyst = Task(
            description=(f"The board meets before week {ctx.week}. Call market_snapshot once and report the "
                         "state of the market. Copy every number from the tool; add 2-5 short observations."),
            expected_output="A MarketSnapshot JSON object.", agent=analyst, output_pydantic=MarketSnapshot,
            guardrail=guard("analyst", MarketSnapshot, lambda s: check_snapshot(s, ctx)),
            guardrail_max_retries=cfg.board_max_retries)
        t_quant = Task(
            description=("Call best_response_plan. If its total fleet is above the fare-cut threshold of "
                         f"{cfg.discount_threshold} vehicles, also call scale_plan to put the same plan at "
                         f"{cfg.discount_threshold} vehicles. Call evaluate_plan on every plan you compare and "
                         "propose the one with the higher total_profit. fleet_by_hub must contain exactly these "
                         f"hubs: {hubs}. total_fleet, expected_weekly_profit and penalty_applies must be copied "
                         "from evaluate_plan."),
            expected_output="A QuantPlan JSON object.", agent=quant, context=[t_analyst],
            output_pydantic=QuantPlan, guardrail=guard("quant", QuantPlan, lambda q: check_quant(q, ctx)),
            guardrail_max_retries=cfg.board_max_retries)
        t_reg = Task(
            description=("Call audit_plan on the Quant's fleet_by_hub, exactly as proposed. Copy "
                         "plan_equity_ratio, equity_minimum, equity_breach, penalty_applies, city_cap_ok, "
                         "dominance_hubs and predatory_hubs from the tool, list the main risks and rate them."),
            expected_output="A RegulatorAudit JSON object.", agent=regulator, context=[t_quant],
            output_pydantic=RegulatorAudit,
            guardrail=guard("regulator", RegulatorAudit, lambda a: check_audit(a, ctx, quant_of(t_quant))),
            guardrail_max_retries=cfg.board_max_retries)
        t_partner = Task(
            description=(
                "Write the board's brief for VeloGrid. Start from the Quant's plan. POLICY: if the Regulator "
                f"reports equity_breach (plan equity below {cfg.equity_threshold}), you MUST change the "
                "recommendation: call rebalance_for_equity on the Quant's plan (or adjust it yourself and check "
                "it with audit_plan) so that the final plan's equity is at least the minimum. Call evaluate_plan "
                "on the final plan and copy its total_fleet and total_profit. In sdg_audit report exactly these "
                f"SDGs with a one-sentence justification each: {sdgs}; metric '{EQUITY_METRIC}', threshold "
                f"{cfg.equity_threshold}, the equity of the Quant's plan and of the final plan (from the tools), "
                "breach_detected, recommendation_changed and what changed. recommended_fleet_by_hub must contain "
                f"exactly these hubs: {hubs}."),
            expected_output="A BoardBrief JSON object.", agent=partner, context=[t_analyst, t_quant, t_reg],
            output_pydantic=BoardBrief,
            guardrail=guard("partner", BoardBrief, lambda b: check_brief(b, ctx, quant_of(t_quant))),
            guardrail_max_retries=cfg.board_max_retries)

        kwargs = dict(agents=[analyst, quant, regulator, partner], tasks=[t_analyst, t_quant, t_reg, t_partner],
                      verbose=cfg.board_verbose, tracing=False)
        if cfg.board_process == "hierarchical":
            kwargs.update(process=Process.hierarchical, manager_llm=self.llm_factory(0.1))
        else:
            kwargs["process"] = Process.sequential
        return Crew(**kwargs)

    def meet(self, ctx: BoardContext) -> BoardResult:
        t0 = time.time()
        rejections = {"analyst": 0, "quant": 0, "regulator": 0, "partner": 0}
        crew = self.build(ctx, rejections)
        result = crew.kickoff()
        names = ["analyst", "quant", "regulator", "partner"]
        schemas = [MarketSnapshot, QuantPlan, RegulatorAudit, BoardBrief]
        parsed = [parse_model(o, s) for o, s in zip(result.tasks_output, schemas)]
        if any(p is None for p in parsed):
            raise RuntimeError("a board task returned no readable contract")
        usage = getattr(result, "token_usage", None)
        usage = usage.model_dump() if hasattr(usage, "model_dump") else (dict(usage) if usage else {})
        return BoardResult(brief=parsed[3], outputs={n: p.model_dump() for n, p in zip(names, parsed)},
                           engine=f"crewai-{self.cfg.board_process}", seconds=time.time() - t0,
                           tokens=int(usage.get("total_tokens", 0) or 0),
                           requests=int(usage.get("successful_requests", 0) or 0), rejections=rejections)


# ============================================================ the board as used by the model
class Board:
    """Runs the configured engine; if the crew fails, the deterministic board decides
    that meeting and the failure is logged (escape capsule, as for the weekly agent) [D12]."""

    def __init__(self, cfg: Config, engine: Any | None = None):
        self.cfg = cfg
        if engine is not None:
            self.engine = engine
        elif cfg.llm_backend == "mock":
            self.engine = DeterministicBoard()
        else:
            self.engine = CrewBoard(cfg)
        self.fallback = DeterministicBoard()

    def meet(self, ctx: BoardContext) -> BoardResult:
        try:
            return self.engine.meet(ctx)
        except Exception as e:  # LLM timeout, verifier retries exhausted, unreadable output ...
            res = self.fallback.meet(ctx)
            res.engine = f"deterministic (fallback after {getattr(self.engine, 'name', 'engine')} error)"
            res.error = f"{type(e).__name__}: {str(e)[:300]}"
            return res
