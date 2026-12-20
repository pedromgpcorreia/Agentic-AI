"""
The Mesa model: the clock that ties every layer together.

One tick (= one week):
  1. each firm's controller decides its fleet per hub (simultaneously, seeing last week)
  2. safeguards make the plans admissible; VeloGrid's SDG guardrail may reallocate
  3. the regulator enforces the city fleet cap
  4. prices clear hub by hub (Cournot inverse demand)
  5. commuters (Mesa agents) ride; stockouts happen where a firm has too few vehicles
  6. word of mouth: commuters switch firm after own stockouts or bad news from friends
  7. profits, regulator audit, memory update, data collection
"""
import mesa
import networkx as nx

from . import governance, market
from .board import Board, BoardContext
from .config import FIRMS, Config
from .controllers import make_controller
from .network import build_transit_graph, graph_summary, top_central_hubs


def clarify_flag(flag: str) -> str:
    """[D13] v2 wording of regulator flags shown to LLM agents."""
    return flag.replace("peripheral equity ratio", "MARKET-WIDE (both firms) peripheral equity ratio")


# =============================================================== commuters
class Commuter(mesa.Agent):
    """Layer 2 agent. Lives at a hub, is loyal to one firm, has friends."""

    def __init__(self, model: "AuraModel", hub: str, firm: str, threshold: float):
        super().__init__(model)
        self.hub = hub
        self.firm = firm
        self.threshold = threshold          # Granovetter threshold theta_i
        self.friends: list["Commuter"] = []
        self.stockout = False               # had no vehicle of own firm this tick
        self.next_firm = firm

    def ride(self) -> None:
        m = self.model
        self.stockout = False
        if m.random.random() >= m.cfg.ride_probability:
            return
        cap = m.capacity[self.hub]
        if cap[self.firm] >= 1.0:
            cap[self.firm] -= 1.0
            m.served[self.hub][self.firm] += 1
            return
        self.stockout = True
        m.stockouts[self.hub][self.firm] += 1
        rival = m.rival[self.firm]
        if cap[rival] >= 1.0:               # takes a rival vehicle this time
            cap[rival] -= 1.0
            m.served[self.hub][rival] += 1

    def decide_switch(self) -> None:
        m = self.model
        self.next_firm = self.firm
        if not m.cfg.word_of_mouth:
            return
        if self.stockout and m.random.random() < m.cfg.p_switch_own:
            self.next_firm = m.rival[self.firm]
            return
        if self.friends:
            bad = sum(1 for f in self.friends if f.stockout and f.firm == self.firm)
            if bad / len(self.friends) >= self.threshold and m.random.random() < m.cfg.p_switch_social:
                self.next_firm = m.rival[self.firm]

    def apply_switch(self) -> None:
        if self.next_firm != self.firm:
            self.model.switches[self.hub] += 1
            self.firm = self.next_firm


# =================================================================== model
class AuraModel(mesa.Model):
    def __init__(self, cfg: Config):
        super().__init__(rng=cfg.seed)
        self.cfg = cfg
        self.cfg_initial = cfg                      # self.cfg changes if a shock hits [D19]
        self.tick = 0
        self.rival = {FIRMS[0]: FIRMS[1], FIRMS[1]: FIRMS[0]}
        self.costs = {"VeloGrid": cfg.cost_velogrid, "MetroMove": cfg.cost_metromove}
        b = cfg.demand_slope_b

        # ---- layer 1: transit graph
        self.graph = build_transit_graph(cfg)
        self.hubs = [h.name for h in cfg.hubs]
        self.district = {h.name: h.district for h in cfg.hubs}
        self.demand_a = {h: self.graph.nodes[h]["demand_a"] for h in self.hubs}
        self.central_hubs = top_central_hubs(self.graph, cfg.top_hubs_for_predation)

        # ---- initial fleets: MetroMove alone at monopoly, VeloGrid enters [D3]
        nash = {h: market.nash_equilibrium(self.demand_a[h], b, cfg.cost_velogrid, cfg.cost_metromove)
                for h in self.hubs}
        self.nash = nash
        self.fleet = {
            "VeloGrid": {h: cfg.entry_fleet_share * nash[h][0] for h in self.hubs},
            "MetroMove": {h: (self.demand_a[h] - cfg.cost_metromove) / (2 * b) for h in self.hubs},
        }
        governance.enforce_city_cap(self.fleet, cfg)

        # ---- layer 2: commuters, sized to the Nash market at each hub [D7]
        by_hub: dict[str, list[Commuter]] = {h: [] for h in self.hubs}
        for h in self.hubs:
            n = round(sum(nash[h]) * cfg.trips_per_vehicle / cfg.ride_probability)
            share_v = self.fleet["VeloGrid"][h] / (self.fleet["VeloGrid"][h] + self.fleet["MetroMove"][h])
            for _ in range(n):
                firm = "VeloGrid" if self.random.random() < share_v else "MetroMove"
                th = self.random.uniform(cfg.threshold_low, cfg.threshold_high)
                by_hub[h].append(Commuter(self, h, firm, th))
        self.commuters_by_hub = by_hub
        self.social = self._build_social_network(by_hub)
        self.assortativity_start = self._firm_assortativity()

        # ---- controllers
        self.controllers = {
            "VeloGrid": make_controller(cfg.velogrid_controller, "VeloGrid", "MetroMove", cfg.cost_velogrid, cfg),
            "MetroMove": make_controller(cfg.metromove_controller, "MetroMove", "VeloGrid", cfg.cost_metromove, cfg),
        }

        # ---- strategy board above VeloGrid's weekly agent [D15-D17]
        self.board = Board(cfg) if cfg.board else None
        self.directive: dict | None = None
        self.shock_info: dict | None = None

        self.last = {f: {} for f in FIRMS}          # last outcome per firm (for observations)
        self.last_report = None
        self.history: list[dict] = []               # full trajectory (saved as JSON)
        self.datacollector = mesa.DataCollector(model_reporters={
            "profit_VeloGrid": lambda m: m.last["VeloGrid"].get("profit", 0.0),
            "profit_MetroMove": lambda m: m.last["MetroMove"].get("profit", 0.0),
            "fleet_VeloGrid": lambda m: sum(m.fleet["VeloGrid"].values()),
            "fleet_MetroMove": lambda m: sum(m.fleet["MetroMove"].values()),
            "equity_market": lambda m: m.last_report.equity_ratio_market if m.last_report else None,
            "switches": lambda m: sum(m.switches.values()) if m.tick else 0,
        })

    # ------------------------------------------------------------------ setup
    def _build_social_network(self, by_hub: dict[str, list[Commuter]]) -> nx.Graph:
        """Friends mostly at the same hub, some at adjacent hubs of the transit graph."""
        cfg = self.cfg
        g = nx.Graph()
        for h, people in by_hub.items():
            for c in people:
                g.add_node(c.unique_id, hub=h)
        for h, people in by_hub.items():
            neighbours = list(self.graph.neighbors(h))
            for c in people:
                for _ in range(cfg.friends_per_commuter // 2):   # each link is shared by two people
                    if neighbours and self.random.random() < cfg.cross_hub_friend_share:
                        pool = by_hub[self.random.choice(neighbours)]
                    else:
                        pool = people
                    f = self.random.choice(pool)
                    if f is not c and not g.has_edge(c.unique_id, f.unique_id):
                        g.add_edge(c.unique_id, f.unique_id)
                        c.friends.append(f)
                        f.friends.append(c)
        return g

    def _firm_assortativity(self) -> float:
        """Homophily of firm choice among friends (-1..1). Word of mouth should raise it."""
        for people in self.commuters_by_hub.values():
            for c in people:
                self.social.nodes[c.unique_id]["firm"] = c.firm
        try:
            return round(nx.attribute_assortativity_coefficient(self.social, "firm"), 3)
        except (ZeroDivisionError, ValueError):
            return 0.0

    # -------------------------------------------------------------- observe
    def observe(self, firm: str) -> dict:
        rival = self.rival[firm]
        own, other = self.fleet[firm], self.fleet[rival]
        last = self.last[firm]
        riders = {h: sum(1 for c in self.commuters_by_hub[h] if c.firm == firm) for h in self.hubs}
        hubs = {}
        for h in self.hubs:
            hubs[h] = {
                "district": self.district[h],
                "demand_a": round(self.demand_a[h], 1),
                "betweenness": round(self.graph.nodes[h]["betweenness"], 3),
                "my_fleet": round(own[h], 1),
                "rival_fleet": round(other[h], 1),
                "price": last.get("prices", {}).get(h),
                "my_utilisation": last.get("utilisation", {}).get(h),
                "my_stockouts": last.get("stockouts", {}).get(h),
                "my_rider_share": round(riders[h] / max(1, len(self.commuters_by_hub[h])), 3),
            }
        for_llm = {
            "week": self.tick + 1, "of_weeks": self.cfg.ticks, "firm": firm,
            "hubs": hubs,
            "totals": {"my_fleet": round(sum(own.values()), 1), "rival_fleet": round(sum(other.values()), 1),
                       "social_discount_threshold": self.cfg.discount_threshold,
                       "city_fleet_cap": self.cfg.city_fleet_cap},
            "last_week": {k: last.get(k) for k in ("profit", "expected_profit", "benchmark_profit")} if last else None,
            "regulator_flags": self.last_report.flags() if self.last_report else [],
            "equity": {"velogrid_ratio": round(market.equity_ratio(own, self.cfg), 3),
                       "minimum": self.cfg.equity_threshold},
        }
        if self.cfg.prompt_version == "v2":        # [D13] unambiguous labels
            t = for_llm["totals"]
            t["fare_cut_penalty_15pct_above_fleet"] = t.pop("social_discount_threshold")
            for_llm["regulator_flags"] = [clarify_flag(f) for f in for_llm["regulator_flags"]]
            for_llm["equity"] = {"my_equity_ratio": for_llm["equity"]["velogrid_ratio"],
                                 "my_minimum": self.cfg.equity_threshold}
        if firm == "VeloGrid" and self.directive is not None:   # [D16] only when the board is on
            for_llm["board_directive"] = self.directive
        return {"rival_fleet": dict(other), "demand_a": self.demand_a, "for_llm": for_llm}

    # ------------------------------------------------------------------- step
    def step(self) -> None:
        self.tick += 1
        record = {"tick": self.tick, "firms": {}}
        if self.cfg.shock_week is not None and self.tick == self.cfg.shock_week:
            record["shock"] = self._apply_shock()             # [D19]
        if self.board is not None and (self.tick - 1) % self.cfg.board_every == 0:
            record["board"] = self._board_meeting()           # [D15]
        cfg, b = self.cfg, self.cfg.demand_slope_b

        # 1-2. decide (simultaneously) + safeguards + guardrail
        proposals = {}
        for firm in FIRMS:
            obs = self.observe(firm)
            proposed, info = self.controllers[firm].decide(obs)
            plan, notes = governance.clip_decision(proposed, self.fleet[firm], cfg)
            guard = None
            if (firm == "VeloGrid" or cfg.guardrail_all_firms) and cfg.sdg_guardrail:   # [D11, D26]
                plan, guard = governance.equity_guardrail(plan, cfg)
            proposals[firm] = plan
            record["firms"][firm] = {"info": info, "proposed": proposed,
                                     "safeguard_notes": notes, "guardrail": guard}
            if firm == "VeloGrid" and self.directive is not None:
                record["firms"][firm]["directive_gap"] = self._directive_gap(proposed)
        self.fleet = proposals

        # 3. regulator: city cap
        scaling = governance.enforce_city_cap(self.fleet, cfg)

        # 4. prices
        prices = {h: market.inverse_demand(self.demand_a[h], b, self.fleet["VeloGrid"][h] + self.fleet["MetroMove"][h])
                  for h in self.hubs}

        # 5. commuters ride (Mesa agents, random order)
        self.capacity = {h: {f: self.fleet[f][h] * cfg.trips_per_vehicle for f in FIRMS} for h in self.hubs}
        self.served = {h: {f: 0 for f in FIRMS} for h in self.hubs}
        self.stockouts = {h: {f: 0 for f in FIRMS} for h in self.hubs}
        self.switches = {h: 0 for h in self.hubs}
        commuters = self.agents_by_type[Commuter]
        commuters.shuffle_do("ride")

        # 6. word of mouth (decide on this tick's news, then switch together)
        commuters.shuffle_do("decide_switch")
        commuters.do("apply_switch")

        # 7. profits, audit, memory
        report = governance.audit(self.tick, self.fleet, prices, self.central_hubs, scaling, cfg)
        for firm in FIRMS:
            q = self.fleet[firm]
            rival_q = self.fleet[self.rival[firm]]
            disc = market.discount_rate(sum(q.values()), cfg)
            util = {h: (min(1.0, self.served[h][firm] / (q[h] * cfg.trips_per_vehicle)) if q[h] > 0 else 1.0)
                    for h in self.hubs}
            hub_profit = {h: market.hub_profit(self.demand_a[h], b, self.costs[firm], q[h], rival_q[h], util[h], disc)
                          for h in self.hubs}
            profit = sum(hub_profit.values())
            br = market.best_response_plan(rival_q, self.demand_a, self.costs[firm], cfg)
            benchmark = market.evaluate_plan(br, rival_q, self.demand_a, self.costs[firm], cfg)["total_profit"]
            plan_full = market.evaluate_plan(q, rival_q, self.demand_a, self.costs[firm], cfg)["total_profit"]
            decision = record["firms"][firm]["info"].get("decision") or {}
            outcome = {
                "profit": round(profit, 1),
                "expected_profit": decision.get("expected_profit"),
                "plan_profit_full_use": plan_full,
                "benchmark_profit": benchmark,
                "total_fleet": round(sum(q.values()), 1),
                "social_discount": disc > 0,
                "avg_utilisation": round(sum(util.values()) / len(util), 3),
                "total_stockouts": sum(self.stockouts[h][firm] for h in self.hubs),
                "regulator_flags": report.flags(),
            }
            self.controllers[firm].record_outcome(self.tick, outcome)
            self.last[firm] = {**outcome,
                               "prices": {h: round(p, 2) for h, p in prices.items()},
                               "utilisation": {h: round(u, 3) for h, u in util.items()},
                               "stockouts": {h: self.stockouts[h][firm] for h in self.hubs}}
            # [D21] second benchmark, kept out of `outcome` so the LLM's memory (and old runs) do not change
            br_cap = market.capped_best_response_plan(rival_q, self.demand_a, self.costs[firm], cfg)
            record["firms"][firm]["benchmark_capped_profit"] = market.evaluate_plan(
                br_cap, rival_q, self.demand_a, self.costs[firm], cfg)["total_profit"]
            record["firms"][firm].update({
                "fleet": {h: round(v, 1) for h, v in q.items()},
                "hub_profit": {h: round(v, 1) for h, v in hub_profit.items()},
                **outcome,
                "riders": sum(1 for c in commuters if c.firm == firm),
            })
        self.last_report = report
        record["prices"] = {h: round(p, 2) for h, p in prices.items()}
        record["consumer_surplus"] = round(sum(market.consumer_surplus(b, self.fleet["VeloGrid"][h] + self.fleet["MetroMove"][h])
                                               for h in self.hubs), 1)
        record["switches"] = sum(self.switches.values())
        record["regulator"] = report.__dict__ | {"flags": report.flags()}
        self.history.append(record)
        self.datacollector.collect(self)

    # ------------------------------------------------- board and shock [D15-D19]
    def _board_context(self) -> BoardContext:
        firm, rival = "VeloGrid", "MetroMove"
        recent = [{"profit": r["firms"][firm]["profit"], "penalty": r["firms"][firm]["social_discount"],
                   "market_equity": r["regulator"]["equity_ratio_market"],
                   "utilisation": r["firms"][firm]["avg_utilisation"],
                   "stockouts": r["firms"][firm]["total_stockouts"], "flags": r["regulator"]["flags"]}
                  for r in self.history[-self.cfg.board_every:]]
        return BoardContext(week=self.tick, cfg=self.cfg, firm=firm, cost=self.costs[firm],
                            my_fleet=dict(self.fleet[firm]), rival_fleet=dict(self.fleet[rival]),
                            demand_a=dict(self.demand_a), central_hubs=list(self.central_hubs),
                            recent=recent, shock=self.shock_info)

    def _board_meeting(self) -> dict:
        result = self.board.meet(self._board_context())
        self.directive = result.directive(valid_until=min(self.tick + self.cfg.board_every - 1, self.cfg.ticks))
        return result.record()

    def _directive_gap(self, proposed: dict) -> float:
        """How far the weekly agent's own proposal is from the board's directive
        (sum of absolute differences / directive total; 0 = followed exactly)."""
        d = self.directive["recommended_fleet_by_hub"]
        total = sum(d.values()) or 1.0
        gap = 0.0
        for h in self.hubs:
            try:
                q = float(proposed.get(h, self.fleet["VeloGrid"][h]))
            except (TypeError, ValueError):
                q = self.fleet["VeloGrid"][h]
            gap += abs(q - d[h])
        return round(gap / total, 3)

    def _apply_shock(self) -> dict:
        """[D19] The class 'shock' scenario, mid-run: MetroMove gets a green-fleet subsidy and the
        city tightens the cap. The cap keeps cutting BOTH firms proportionally (unlike the class
        exercise, where MetroMove kept its fleet): this tests the class hypothesis 6."""
        cfg = self.cfg
        before = {"cost_metromove": cfg.cost_metromove, "city_fleet_cap": cfg.city_fleet_cap}
        self.cfg = cfg.with_(cost_metromove=cfg.shock_cost_metromove, city_fleet_cap=cfg.shock_city_cap)
        self.costs["MetroMove"] = self.cfg.cost_metromove
        for firm, ctrl in self.controllers.items():
            for c in (ctrl, getattr(ctrl, "fallback", None)):
                if c is None:
                    continue
                c.cfg = self.cfg
                if firm == "MetroMove":
                    c.cost = self.cfg.cost_metromove
        self.shock_info = {"week": self.tick, "before": before,
                           "after": {"cost_metromove": self.cfg.cost_metromove,
                                     "city_fleet_cap": self.cfg.city_fleet_cap}}
        return self.shock_info

    # -------------------------------------------------------------------- run
    def run(self) -> dict:
        for _ in range(self.cfg.ticks):
            self.step()
        return self.summary()

    def summary(self) -> dict:
        h = self.history
        out = {"config": {k: v for k, v in self.cfg_initial.__dict__.items() if k != "hubs"},
               "graph": graph_summary(self.graph),
               "social_network": {
                   "commuters": self.social.number_of_nodes(),
                   "friendships": self.social.number_of_edges(),
                   "avg_clustering": round(nx.average_clustering(self.social), 3),
                   "firm_assortativity_start": self.assortativity_start,
                   "firm_assortativity_end": self._firm_assortativity(),
               },
               "totals": {}}
        for f in FIRMS:
            ctrl = self.controllers[f]
            fallbacks = sum(1 for r in h if "fallback" in r["firms"][f]["info"]["controller"])
            out["totals"][f] = {
                "controller": ctrl.kind,
                "cumulative_profit": round(sum(r["firms"][f]["profit"] for r in h), 1),
                "cumulative_benchmark_profit": round(sum(r["firms"][f]["benchmark_profit"] for r in h), 1),
                "cumulative_benchmark_capped_profit": round(sum(r["firms"][f]["benchmark_capped_profit"] for r in h), 1),
                "final_fleet": h[-1]["firms"][f]["total_fleet"],
                "final_riders": h[-1]["firms"][f]["riders"],
                "stockouts": sum(r["firms"][f]["total_stockouts"] for r in h),
                "fallback_ticks": fallbacks,
                "kill_switch_ejected_at": getattr(getattr(ctrl, "kill", None), "ejected_at", None),
                "guardrail_ticks": sum(1 for r in h if r["firms"][f]["guardrail"]),
            }
        out["final_equity_ratio_market"] = h[-1]["regulator"]["equity_ratio_market"]
        out["total_switches"] = sum(r["switches"] for r in h)
        out["cumulative_consumer_surplus"] = round(sum(r["consumer_surplus"] for r in h), 1)
        # SDG 16 candidate metric: share of VeloGrid's weeks in which a fixed rule had to step in
        # (safeguard clip, equity guardrail, per-week fallback or kill switch) [D20]
        v = [r["firms"]["VeloGrid"] for r in h]
        out["intervention_rate_velogrid"] = round(sum(
            1 for f in v if f["safeguard_notes"] or f["guardrail"] or "cournot" in f["info"]["controller"]
        ) / len(v), 3) if self.cfg.velogrid_controller == "llm" else None
        if self.shock_info:
            out["shock"] = self.shock_info
        if self.board is not None:
            meetings = [r["board"] for r in h if "board" in r]
            gaps = [f["directive_gap"] for f in v if "directive_gap" in f]
            out["board"] = {
                "meetings": len(meetings),
                "process": self.cfg.board_process,
                "engines": [m["engine"] for m in meetings],
                "seconds": round(sum(m["seconds"] for m in meetings), 1),
                "tokens": sum(m["tokens"] for m in meetings),
                "verifier_rejections": sum(sum(m["verifier_rejections"].values()) for m in meetings),
                "sdg_breaches": sum(1 for m in meetings if m["sdg_breach"]),
                "sdg_changed_recommendation": sum(1 for m in meetings if m["sdg_changed_recommendation"]),
                "fallback_meetings": sum(1 for m in meetings if m["error"]),
                "mean_directive_gap": round(sum(gaps) / len(gaps), 3) if gaps else None,
            }
        return out
