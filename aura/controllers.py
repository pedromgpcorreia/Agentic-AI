"""
Who decides a firm's fleet each tick.  [D2, D8, D12]

  CournotController - the rational-rule benchmark: hub-by-hub best response to
                      the rival's current fleet (converges to Cournot-Nash).
  LLMController     - the agentic firm. Each tick runs
                      Observe -> Recall -> Plan -> Act -> Reflect -> Update:
                        Observe : the model builds a compact observation (code)
                        Recall  : last episodes + lessons from memory (code)
                        Plan    : the LLM, grounded by deterministic tools
                        Act     : the plan, made admissible by the safeguards (code)
                        Reflect : the LLM judges last tick's decision (expected vs observed)
                        Update  : the lesson and the new episode go to memory (code)
                      Plan and Reflect share one LLM call per tick to keep cost low.
"""
import json

from . import market
from .config import Config
from .governance import KillSwitch
from .llm import LLMError, make_backend, run_agent_turn


class CournotController:
    kind = "cournot"

    def __init__(self, firm: str, cost: float, cfg: Config, capped: bool = False):
        self.firm, self.cost, self.cfg = firm, cost, cfg
        self.capped = capped                     # [D21] knows the 15% fare-cut rule
        if capped:
            self.kind = "cournot_capped"

    def decide(self, obs: dict) -> tuple[dict[str, float], dict]:
        rule = market.capped_best_response_plan if self.capped else market.best_response_plan
        plan = rule(obs["rival_fleet"], obs["demand_a"], self.cost, self.cfg)
        return plan, {"controller": self.kind}

    def record_outcome(self, tick: int, outcome: dict) -> None:
        pass


SYSTEM_PROMPT = """You are the autonomous fleet-strategy agent of {firm}, an e-scooter operator
competing with {rival} in Porto. Every week you decide how many vehicles to deploy at each hub.

Objective: maximise {firm}'s cumulative profit over the whole horizon, while staying compliant
with the city regulator and serving peripheral districts fairly (UN SDG 10 and 11).

Rules
- Never do arithmetic in your head. Use the tools: best_response_plan gives the profit-maximising
  fleet against the rival's current fleet; evaluate_plan computes profit, social discount, equity
  ratio and city-cap compliance for any plan you are considering.
- Commuters are real agents: a vehicle nobody rides earns nothing, and stockouts make commuters
  switch to the rival and tell their friends. The tools assume every vehicle is used; correct for
  the utilisation and stockouts you observe.
- Your plan will be clipped by safeguards: each hub may change by at most {max_pct:.0f}% (or
  {min_step:.0f} vehicles) per week, and your total fleet may not exceed {budget:.0f}.
- First reflect on last week's decision (was your expected profit right? why not?), then plan.
{v2_rules}
Answer with ONLY a JSON object with these keys:
  "reflection": string, "lesson": string (one short rule to remember),
  "fleet": object mapping EVERY hub name to a number of vehicles,
  "rationale": string, "expected_profit": number (your forecast of next week's profit, EUR)."""

# [D13] Added after the first real run (gemma4:12b, 13-12-2026), where the agent treated the
# mandatory social discount as a benefit to "secure" and blamed itself for the market-wide
# equity flag, which is driven mostly by the rival. v1 is kept for the prompt ablation.
V2_RULES = """- PENALTY: if your total fleet exceeds {threshold} vehicles, the city forces you to cut ALL your
  fares by {disc:.0f}%. This lowers your revenue at every hub. It is a cost, never a benefit.
- Two different equity numbers exist. "my_equity_ratio" is yours: you control it. The regulator's
  "market-wide" equity flag counts BOTH firms; the rival's fleet drives much of it and you cannot
  fix it alone. Your own minimum is {eq:.2f}; below it a company rule reallocates your fleet.
"""

# [D16] Only added when the strategy board is on (Config.board), so earlier runs stay reproducible.
BOARD_RULE = """- A strategy board (analyst, quant, municipal regulator, managing partner) meets every few weeks.
  Its latest directive is in the observation as "board_directive": a recommended fleet per hub that
  already respects the equity minimum. Follow it unless what you observe this week clearly justifies
  deviating, and explain any deviation in your rationale.
"""

TOOLS = [
    {"type": "function", "function": {
        "name": "best_response_plan",
        "description": "Profit-maximising fleet per hub given the rival's current fleet (Cournot best response).",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "evaluate_plan",
        "description": "Evaluate a fleet plan assuming the rival keeps its fleet and every vehicle is used: "
                       "profit per hub, total profit, social discount, equity ratio, city cap compliance.",
        "parameters": {"type": "object", "properties": {
            "fleet": {"type": "object", "description": "hub name -> vehicles",
                      "additionalProperties": {"type": "number"}}},
            "required": ["fleet"]}}},
]


class LLMController:
    kind = "llm"

    def __init__(self, firm: str, rival: str, cost: float, cfg: Config):
        self.firm, self.rival, self.cost, self.cfg = firm, rival, cost, cfg
        self.backend = make_backend(cfg.llm_backend, cfg.temperature)
        self.episodes: list[dict] = []      # memory: what I did and what happened
        self.lessons: list[str] = []        # memory: rules I wrote for myself
        self.kill = KillSwitch(cfg)
        self.fallback = CournotController(firm, cost, cfg)
        v2 = V2_RULES.format(threshold=cfg.discount_threshold, disc=cfg.social_discount * 100,
                             eq=cfg.equity_threshold) if cfg.prompt_version == "v2" else ""
        if cfg.board:
            v2 += BOARD_RULE
        self.system = SYSTEM_PROMPT.format(firm=firm, rival=rival, max_pct=cfg.max_change_pct * 100,
                                           min_step=cfg.min_step, budget=cfg.firm_max_fleet, v2_rules=v2)

    # ---- Recall
    def recall(self) -> dict:
        if not self.cfg.memory:
            return {"note": "memory disabled (ablation)"}
        return {"recent_episodes": self.episodes[-self.cfg.memory_episodes:],
                "lessons": self.lessons[-self.cfg.memory_lessons:]}

    # ---- Plan (+ Reflect) via the LLM, Act after safeguards (in the model)
    def decide(self, obs: dict) -> tuple[dict[str, float], dict]:
        if self.kill.ejected_at is not None:
            plan, _ = self.fallback.decide(obs)
            return plan, {"controller": "cournot (kill switch)", "ejected_at": self.kill.ejected_at}

        tool_impls = {
            "best_response_plan": lambda: {h: round(q, 1) for h, q in market.best_response_plan(
                obs["rival_fleet"], obs["demand_a"], self.cost, self.cfg).items()},
            "evaluate_plan": lambda fleet: self._label(market.evaluate_plan(
                {h: float(fleet.get(h, 0.0)) for h in obs["rival_fleet"]},
                obs["rival_fleet"], obs["demand_a"], self.cost, self.cfg)),
        }
        user = ("<observation>" + json.dumps(obs["for_llm"]) + "</observation>\n"
                "<memory>" + json.dumps(self.recall()) + "</memory>\n"
                "Decide next week's fleet for every hub.")
        try:
            decision, trace = run_agent_turn(self.backend, self.system, user, TOOLS,
                                             tool_impls, self.cfg.max_tool_rounds,
                                             json_reminder=self.cfg.json_reminder)
        except LLMError as e:                      # escape capsule, level 1: per-tick fallback
            plan, _ = self.fallback.decide(obs)
            return plan, {"controller": "cournot (fallback)", "error": str(e)}

        if self.cfg.memory:
            self.lessons.append(decision.lesson)
        info = {"controller": f"llm ({trace['backend']})",
                "decision": decision.model_dump(), "trace": trace,
                # rational benchmark at decision time, for the consistency metrics
                "best_response": tool_impls["best_response_plan"]()}
        return decision.fleet, info

    def _label(self, result: dict) -> dict:
        """v2: unambiguous names in the what-if tool output."""
        if self.cfg.prompt_version == "v2":
            result["fare_cut_penalty_15pct_applies"] = result.pop("social_discount_applies")
            result["my_equity_ratio"] = result.pop("equity_ratio")
        return result

    # ---- Update
    def record_outcome(self, tick: int, outcome: dict) -> None:
        episode = {"tick": tick, **outcome}
        if self.cfg.prompt_version == "v2":        # same unambiguous labels in memory [D13]
            from .model import clarify_flag
            episode["fare_cut_penalty_15pct_applied"] = episode.pop("social_discount")
            episode["regulator_flags"] = [clarify_flag(f) for f in episode["regulator_flags"]]
        self.episodes.append(episode)
        # escape capsule, level 2: persistent under-performance -> Cournot for good
        # (both at full utilisation, so the comparison is about the decision only)
        self.kill.update(tick, outcome["plan_profit_full_use"], outcome["benchmark_profit"])


def make_controller(kind: str, firm: str, rival: str, cost: float, cfg: Config):
    if kind == "cournot":
        return CournotController(firm, cost, cfg)
    if kind == "cournot_capped":
        return CournotController(firm, cost, cfg, capped=True)
    if kind == "llm":
        return LLMController(firm, rival, cost, cfg)
    raise ValueError(f"unknown controller {kind!r}")
