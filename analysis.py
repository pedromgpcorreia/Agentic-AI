"""
Figures and tables for the report, from the saved trajectories (no LLM calls).

  uv run python analysis.py            -> results/figures/*.png + results/analysis_*.csv

1. Benchmarks: weekly VeloGrid profit and fleet, LLM (with / without board) vs the plain
   and the capped Cournot rules [D21], radial, seed 42.
2. Transit graphs: radial vs small-world, node size = betweenness [D4].
3. Social network analysis of the commuter layer [D1, D7]: degree, clustering, firm
   homophily (assortativity) week by week and switching cascades by district, with and
   without word of mouth, both topologies, 10 seeds, Cournot vs Cournot (deterministic
   firms, so every difference comes from the network).
4. Colab runs (gemma4:12b on a T4, results/colab/, 3 seeds each): topology with the board,
   the week-7 shock with the board, and the ablations without the board. Each run is
   compared with the plain and the capped Cournot rule computed week by week against the
   same rival fleet (`cumulative_benchmark_profit`, `cumulative_benchmark_capped_profit`).
5. Tool-call accuracy in the multi-run consistency runs (brief 2.2.3), with the checks of the
   AI log's audit (entry 8): tools used, plan submitted = plan evaluated, stated totals, repairs.
6. Equity rule on both firms with the LLM [D27]: results/colab_d26/ (switch D26 on, board, 3 seeds,
   both topologies) against the same seeds of results/colab/ (rule on VeloGrid only), with
   city-wide equity week by week and VeloGrid's profit in the core and the periphery.
"""
import glob
import json
import re
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

from aura.config import Config
from aura.model import AuraModel

OUT = Path("results")
FIG = OUT / "figures"
# fixed categorical order (one colour per entity, never re-cycled)
C = {"LLM": "#2a6fdb", "LLM + board": "#7b3fbf", "Textbook Cournot": "#c4473a", "Capped Cournot (750)": "#1f9e6e",
     "radial": "#2a6fdb", "small_world": "#e08a1e", "core": "#c4473a", "middle": "#8c8c8c", "periphery": "#1f9e6e"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.25, "lines.linewidth": 2, "font.size": 13})


def load(pattern: str) -> list[dict]:
    return [json.load(open(f, encoding="utf8")) for f in sorted(glob.glob(pattern))]


def weekly(runs: list[dict], key: str) -> list[float]:
    """Mean over runs of a VeloGrid weekly value."""
    return [st.mean(r["trajectory"][t]["firms"]["VeloGrid"][key] for r in runs) for t in range(len(runs[0]["trajectory"]))]


# ------------------------------------------------------------------ 1. benchmarks
def benchmarks() -> pd.DataFrame:
    llm = load("results/trajectories/20261215-093208_00*_consistency-run*.json")
    board = load("results/trajectories/*consistency-run?_radial_llm-vs-cournot_openai_promptv2_board_seed42.json")
    series = {}
    if llm:
        series["LLM"] = (weekly(llm, "profit"), weekly(llm, "total_fleet"), len(llm))
    if board:
        series["LLM + board"] = (weekly(board, "profit"), weekly(board, "total_fleet"), len(board))
    for name, kind in (("Textbook Cournot", "cournot"), ("Capped Cournot (750)", "cournot_capped")):
        m = AuraModel(Config(velogrid_controller=kind, seed=42))
        m.run()
        series[name] = ([r["firms"]["VeloGrid"]["profit"] for r in m.history],
                        [r["firms"]["VeloGrid"]["total_fleet"] for r in m.history], 1)

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 3.3))
    for name, (profit, fleet, n) in series.items():
        weeks = range(1, len(profit) + 1)
        lab = f"{name} (mean of {n})" if n > 1 else name
        a1.plot(weeks, [p / 1000 for p in profit], color=C[name], label=lab)
        a2.plot(weeks, fleet, color=C[name], label=lab)
    a2.axhline(Config().discount_threshold, color="#555", ls="--", lw=1)
    a2.set_ylim(400, 815)
    a2.text(1, 790, "15% fare cut above 750 (dashed)", fontsize=11, color="#555")
    a1.set(title="VeloGrid weekly profit (radial, seed 42)", xlabel="Week", ylabel="Profit (k EUR)")
    a2.set(title="VeloGrid total fleet", xlabel="Week", ylabel="Vehicles")
    h, l = a1.get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.legend(h, l, loc="lower center", ncol=4, fontsize=12, frameon=False)
    fig.savefig(FIG / "benchmarks_profit_fleet.png", dpi=160)
    plt.close(fig)
    df = pd.DataFrame([{"controller": k, "runs": n, "cumulative_profit": round(sum(p), 1),
                        "weeks_above_750": sum(1 for q in f if q > 750), "final_fleet": f[-1]}
                       for k, (p, f, n) in series.items()])
    df.to_csv(OUT / "analysis_benchmarks.csv", index=False)
    return df


# --------------------------------------------------------------- 2. transit graphs
def transit_graphs() -> pd.DataFrame:
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.5))
    rows = []
    for ax, topo in zip(axes, ("radial", "small_world")):
        m = AuraModel(Config(topology=topo, velogrid_controller="cournot", seed=42))
        g = m.graph
        pos = nx.circular_layout(g) if topo == "small_world" else nx.shell_layout(g, [[m.hubs[0]], m.hubs[1:]], scale=2)
        btw = nx.get_node_attributes(g, "betweenness")
        nx.draw_networkx_edges(g, pos, ax=ax, edge_color="#bbb")
        nx.draw_networkx_nodes(g, pos, ax=ax, node_size=[200 + 2500 * btw[n] for n in g],
                               node_color=[C[g.nodes[n]["district"]] for n in g], edgecolors="white", linewidths=2)
        nx.draw_networkx_labels(g, {n: (x * 1.38, y * 1.3) for n, (x, y) in pos.items()}, ax=ax, font_size=12,
                                labels={n: n.replace("_", " ").replace("Campanha", "Campanhã") for n in g})
        ax.set(xlim=(-1.75, 1.75), ylim=(-1.45, 1.45))
        s = {"topology": topo, "edges": g.number_of_edges(), "density": round(nx.density(g), 3),
             "avg_clustering": round(nx.average_clustering(g), 3),
             "avg_path_min": round(nx.average_shortest_path_length(g, weight="travel_min"), 1),
             "max_betweenness": round(max(btw.values()), 3)}
        rows.append(s)
        ax.set_title(f"{topo.replace('_', '-')} (seed 42): density {s['density']}, clustering {s['avg_clustering']}", fontsize=13)
        ax.axis("off")
    for d in ("core", "middle", "periphery"):
        axes[1].scatter([], [], color=C[d], label=d)
    h, l = axes[1].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.legend(h, l, loc="lower center", ncol=3, fontsize=12, frameon=False)
    fig.savefig(FIG / "transit_graphs.png", dpi=160)
    plt.close(fig)
    return pd.DataFrame(rows)


# ------------------------------------------------------- 3. social network analysis
def sna(seeds: int = 10) -> pd.DataFrame:
    rows, weekly_rows = [], []
    for topo in ("radial", "small_world"):
        for wom in (True, False):
            for s in range(seeds):
                m = AuraModel(Config(topology=topo, word_of_mouth=wom, velogrid_controller="cournot", seed=s))
                g = m.social
                deg = [d for _, d in g.degree()]
                switched_by_district = {"core": 0, "middle": 0, "periphery": 0}
                for t in range(m.cfg.ticks):
                    m.step()
                    for h, n in m.switches.items():
                        switched_by_district[m.district[h]] += n
                    weekly_rows.append({"topology": topo, "word_of_mouth": wom, "seed": s, "week": t + 1,
                                        "switches": sum(m.switches.values()),
                                        "assortativity": m._firm_assortativity(),
                                        "velogrid_rider_share": sum(1 for p in m.commuters_by_hub.values()
                                                                    for c in p if c.firm == "VeloGrid") / g.number_of_nodes()})
                pop = {d: sum(len(m.commuters_by_hub[h]) for h in m.hubs if m.district[h] == d) for d in switched_by_district}
                rows.append({"topology": topo, "word_of_mouth": wom, "seed": s,
                             "commuters": g.number_of_nodes(), "friendships": g.number_of_edges(),
                             "mean_degree": round(st.mean(deg), 2), "avg_clustering": round(nx.average_clustering(g), 4),
                             "cross_hub_share": round(sum(1 for u, v in g.edges() if g.nodes[u]["hub"] != g.nodes[v]["hub"])
                                                      / g.number_of_edges(), 3),
                             "assortativity_start": m.assortativity_start, "assortativity_end": m._firm_assortativity(),
                             "total_switches": sum(r["switches"] for r in m.history),
                             **{f"switch_rate_{d}": round(switched_by_district[d] / pop[d], 3) for d in pop}})
    df, wk = pd.DataFrame(rows), pd.DataFrame(weekly_rows)
    df.to_csv(OUT / "analysis_sna_runs.csv", index=False)
    wk.to_csv(OUT / "analysis_sna_weekly.csv", index=False)

    fig, axes = plt.subplots(1, 3, figsize=(13, 3.2))
    for topo in ("radial", "small_world"):
        for wom, ls in ((True, "-"), (False, ":")):
            d = wk[(wk.topology == topo) & (wk.word_of_mouth == wom)].groupby("week").mean(numeric_only=True)
            lab = f"{topo}, {'switching' if wom else 'no switching'}"
            axes[0].plot(d.index, d.switches, color=C[topo], ls=ls, label=lab)
            axes[1].plot(d.index, d.assortativity, color=C[topo], ls=ls, label=lab)
            axes[2].plot(d.index, d.velogrid_rider_share * 100, color=C[topo], ls=ls, label=lab)
    axes[0].set(title="Commuters switching firm", xlabel="Week", ylabel="Switches per week")
    axes[1].set(title="Firm homophily among friends", xlabel="Week", ylabel="Assortativity")
    axes[2].set(title="VeloGrid share of commuters", xlabel="Week", ylabel="% of commuters")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, [x.replace("small_world", "small-world") for x in l], loc="lower center", ncol=4, fontsize=13, frameon=False)
    [a.set_xticks(range(2, 13, 2)) for a in axes]
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(FIG / "sna_contagion.png", dpi=160)
    plt.close(fig)
    return df.groupby(["topology", "word_of_mouth"]).mean(numeric_only=True).drop(columns="seed").round(3)


# ------------------------------------------------------------------ 4. Colab runs
GROUPS = {"A_topology_radial_board": "radial + board", "A_topology_small_world_board": "small-world + board",
          "B_shock7_radial_board": "shock wk 7 + board", "C_ablation_full": "full (no board)",
          "C_ablation_no_memory": "no memory", "C_ablation_no_guardrail": "no guardrail",
          "C_ablation_no_word_of_mouth": "no switching", "C_ablation_prompt_v1": "prompt v1"}


def colab() -> pd.DataFrame:
    rows, shock = [], []
    for f in sorted(glob.glob("results/colab/[ABC]_*.json")):
        unit = Path(f).name.split("__")[0]
        d = json.load(open(f, encoding="utf8"))
        s, traj = d["summary"], d["trajectory"]
        v, mm, b = s["totals"]["VeloGrid"], s["totals"]["MetroMove"], s.get("board") or {}
        fleet = [r["firms"]["VeloGrid"]["total_fleet"] for r in traj]
        rows.append({"experiment": GROUPS[re.sub(r"_seed\d+$", "", unit)], "seed": s["config"]["seed"],
                     "llm_profit": v["cumulative_profit"], "cournot_plain": v["cumulative_benchmark_profit"],
                     "cournot_capped": v["cumulative_benchmark_capped_profit"],
                     "gap_to_capped_pct": round(100 * (v["cumulative_profit"] / v["cumulative_benchmark_capped_profit"] - 1), 1),
                     "weeks_above_750": sum(q > 750 for q in fleet), "final_fleet": v["final_fleet"],
                     "metromove_profit": mm["cumulative_profit"], "fallback_weeks": v["fallback_ticks"],
                     "guardrail_weeks": v["guardrail_ticks"], "equity_ratio": s["final_equity_ratio_market"],
                     "switches": s["total_switches"], "consumer_surplus": s["cumulative_consumer_surplus"],
                     "board_fallback_meetings": b.get("fallback_meetings"),
                     "board_verifier_rejections": b.get("verifier_rejections"), "board_tokens": b.get("tokens")})
        if unit.startswith(("B_", "A_topology_radial")):
            for r in traj:
                shock.append({"run": "shock" if unit.startswith("B_") else "no shock", "week": r["tick"],
                              "VeloGrid": r["firms"]["VeloGrid"]["profit"], "MetroMove": r["firms"]["MetroMove"]["profit"],
                              "VeloGrid fleet": r["firms"]["VeloGrid"]["total_fleet"]})
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "analysis_colab_runs.csv", index=False)
    order = [e for e in GROUPS.values() if e in set(df.experiment)]
    g = df.groupby("experiment", sort=False)
    summary = pd.DataFrame({"runs": g.size(), "llm_mean": g.llm_profit.mean().round(0), "llm_sd": g.llm_profit.std().round(0),
                            "plain_mean": g.cournot_plain.mean().round(0), "capped_mean": g.cournot_capped.mean().round(0),
                            "gap_to_capped_pct": g.gap_to_capped_pct.mean().round(1),
                            "weeks_above_750": g.weeks_above_750.mean().round(1), "guardrail_weeks": g.guardrail_weeks.mean().round(1),
                            "metromove_mean": g.metromove_profit.mean().round(0), "switches": g.switches.mean().round(0),
                            "board_fallback_meetings": g.board_fallback_meetings.sum(min_count=1)}).loc[order]
    summary.to_csv(OUT / "analysis_colab_summary.csv")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.4), gridspec_kw={"width_ratios": [3, 2]})
    for i, e in enumerate(order):
        d = df[df.experiment == e]
        a1.scatter([i] * len(d), d.llm_profit / 1000, color=C["LLM"], s=28, zorder=3, label="LLM run" if i == 0 else None)
        a1.hlines(d.llm_profit.mean() / 1000, i - 0.28, i + 0.28, color=C["LLM"], lw=2.5)
        a1.hlines(d.cournot_capped.mean() / 1000, i - 0.32, i + 0.32, color=C["Capped Cournot (750)"], lw=1.5, ls="--",
                  label="Capped Cournot (750, same rival)" if i == 0 else None)
        a1.hlines(d.cournot_plain.mean() / 1000, i - 0.32, i + 0.32, color=C["Textbook Cournot"], lw=1.5, ls=":",
                  label="Textbook Cournot (same rival)" if i == 0 else None)
    a1.set_xticks(range(len(order)), order, rotation=25, ha="right", fontsize=11)
    a1.set(title="VeloGrid 12-week profit, gemma4:12b, 3 seeds each", ylabel="Profit (thousand EUR)")
    a1.legend(fontsize=11, frameon=False, loc="lower left")
    sk = pd.DataFrame(shock).groupby(["run", "week"]).mean().reset_index()
    for run, ls in (("no shock", ":"), ("shock", "-")):
        d = sk[sk.run == run]
        a2.plot(d.week, d.VeloGrid / 1000, color=C["LLM"], ls=ls, label=f"VeloGrid, {run}")
        a2.plot(d.week, d.MetroMove / 1000, color=C["Textbook Cournot"], ls=ls, label=f"MetroMove, {run}")
    a2.axvline(7, color="#555", lw=1, ls="--")
    a2.text(7.2, 34, "Shock in week 7:\nMetroMove cost 45 to 22,\ncity cap 1,400 to 1,150", fontsize=9, color="#555", va="center")
    a2.set(title="Week-7 shock, board (mean of 3 seeds)", xlabel="Week", ylabel="Weekly profit (thousand EUR)")
    a2.legend(fontsize=10, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "colab_experiments.png", dpi=160)
    plt.close(fig)
    return summary


# ------------------------------------------------- 5. tool-call accuracy (brief 2.2.3)
# a claim about THIS week's plan in the rationale, e.g. "a total fleet of 740" (same rule as AI log, entry 8)
CLAIM = re.compile(r"total fleet(?: size)?(?: of| is| to|:)?\s*(?:approximately |about |~)?(\d{3,4}(?:\.\d+)?)", re.I)
CONSISTENCY = {"without board": "results/trajectories/20261215-093208_00*_consistency-run*.json",
               "with board": "results/trajectories/20261215-010844_00*_consistency-run*.json"}


def tool_calls() -> pd.DataFrame:
    """Tool-call accuracy in the multi-run consistency runs (3 identical runs per setting).
    Same checks as the audit of entry 8: did the agent use the tools, did it submit a plan it
    had evaluated, is the total it writes right, did the JSON need a repair."""
    def same(p, q):
        return set(p) == set(q) and all(abs(p[h] - q[h]) < 0.51 for h in p)

    rows = []
    for setting, pattern in CONSISTENCY.items():
        for run_no, run in enumerate(load(pattern), 1):
            for week in run["trajectory"]:
                v = week["firms"]["VeloGrid"]
                info = v.get("info", {})
                d, tr = info.get("decision"), info.get("trace", {})
                r = {"setting": setting, "run": run_no, "week": week["tick"],
                     "fallback": d is None, "over_750": v["total_fleet"] > 750}
                if d:
                    calls = tr.get("tool_calls", [])
                    evaluated = [json.loads(c["args"]).get("fleet", {}) for c in calls if c["name"] == "evaluate_plan"]
                    claims = [float(x) for x in CLAIM.findall(d["rationale"])]
                    total = sum(d["fleet"].values())
                    r.update(tool_calls=len(calls), plans_evaluated=len(evaluated),
                             submitted_was_evaluated=any(same(d["fleet"], e) for e in evaluated),
                             claimed_total=claims[0] if claims else None,
                             claim_wrong=bool(claims) and abs(claims[0] - total) > 1,
                             repaired=tr.get("repairs", 0) > 0)
                rows.append(r)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "analysis_tool_calls_runs.csv", index=False)
    llm = df[~df.fallback]
    out = pd.DataFrame({s: {
        "decisions": len(g),
        "fallback weeks": int(df[df.setting == s].fallback.sum()),
        "called at least one tool": (g.tool_calls > 0).mean(),
        "mean tool calls per decision": g.tool_calls.mean(),
        "submitted a plan it had evaluated": g.submitted_was_evaluated.astype(bool).mean(),
        "stated this week's total": g.claimed_total.notna().mean(),
        "stated total was wrong": (g.claim_wrong.astype(bool).sum() / g.claimed_total.notna().sum()
                                   if g.claimed_total.notna().any() else float("nan")),
        "JSON needed a repair": g.repaired.astype(bool).mean(),
        "final fleet above 750": df[df.setting == s].over_750.mean(),
    } for s, g in llm.groupby("setting")}).round(3)
    out.to_csv(OUT / "analysis_tool_calls.csv")
    return out


def d26() -> pd.DataFrame:
    """[D27] Equity rule on both firms (switch D26) vs VeloGrid only, gemma4:12b with the board."""
    hubs = {h.name: h.district for h in Config().hubs}
    rows = []
    for rule, pattern in (("VeloGrid only", "results/colab/A_topology_*_board_seed*.json"),
                          ("both firms", "results/colab_d26/[DE]_d26_*_board_seed*.json")):
        for f in sorted(glob.glob(pattern)):
            d = json.load(open(f, encoding="utf8"))
            s, traj = d["summary"], d["trajectory"]
            v, mm = s["totals"]["VeloGrid"], s["totals"]["MetroMove"]
            eq = [r["regulator"]["equity_ratio_market"] for r in traj]
            by_district = {k: sum(r["firms"]["VeloGrid"]["hub_profit"][h] for r in traj for h in hubs if hubs[h] == k)
                           for k in ("core", "periphery")}
            m_fleet = {k: st.mean(sum(r["firms"]["MetroMove"]["fleet"][h] for h in hubs if hubs[h] == k) for r in traj)
                       for k in ("core", "periphery")}
            rows.append({"rule": rule, "topology": s["config"]["topology"], "seed": s["config"]["seed"],
                         "profit_VeloGrid": v["cumulative_profit"], "profit_MetroMove": mm["cumulative_profit"],
                         "consumer_surplus": s["cumulative_consumer_surplus"], "switches": s["total_switches"],
                         "equity_mean": round(st.mean(eq), 3), "weeks_equity_below_060": sum(e < 0.60 for e in eq),
                         "metromove_guardrail_weeks": mm["guardrail_ticks"], "velogrid_guardrail_weeks": v["guardrail_ticks"],
                         "velogrid_fallback_weeks": v["fallback_ticks"],
                         "velogrid_profit_core": round(by_district["core"], 1),
                         "velogrid_profit_periphery": round(by_district["periphery"], 1),
                         "metromove_fleet_core": round(m_fleet["core"], 1),
                         "metromove_fleet_periphery": round(m_fleet["periphery"], 1)})
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "analysis_d26_runs.csv", index=False)
    g = df.drop(columns="seed").groupby(["topology", "rule"], sort=False).mean().round(3)
    g.to_csv(OUT / "analysis_d26_summary.csv")
    return g


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 200)
    print("== benchmarks (radial, seed 42) ==\n", benchmarks().to_string(index=False))
    print("\n== transit graphs ==\n", transit_graphs().to_string(index=False))
    print("\n== social network (means over seeds) ==\n", sna().T.to_string())
    print("\n== Colab runs (gemma4:12b, 3 seeds) ==\n", colab().to_string())
    print("\n== tool-call accuracy, consistency runs (3 identical runs each) ==\n", tool_calls().to_string())
    print("\n== equity rule on both firms, gemma4:12b + board, 3 seeds [D27] ==\n", d26().T.to_string())
    print(f"\nfigures in {FIG}")
