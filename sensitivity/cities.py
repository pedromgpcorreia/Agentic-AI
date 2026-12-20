"""
Intermediate cities between radial and small-world, with rule-based firms (no LLM), 10 seeds per city.

  uv run python sensitivity/cities.py   -> sensitivity/cities/cities.csv + sensitivity/sensitivity_cities.png

Complements the sensitivity analysis of this folder (D23), which keeps the radial city. Answers the
professors' question at the presentation ("did you test other kinds of city?") and next step 3 of slide 11.

Start from the radial city and add k shortcuts between outer hubs, one at a time (k = 0..8). With 8
shortcuts the city has 20 links, the density of the small-world city. The shortcuts are drawn at random
per seed and are nested: the city with k+1 shortcuts keeps the k of the previous one. The real
small-world city is run as a reference.

MetroMove follows the plain Cournot rule. VeloGrid is run with the capped rule (D21), as in D23, and with
the plain rule, for comparison with the topology sweep of `experiments.py`. The figure uses the capped
rule: with the plain one, a city whose fleet grows one week more slowly also starts paying the 15% fare
cut one week later, and that week (about 8k EUR) hides the effect of the city (AI log, entry 15).

Nothing in aura/ is changed: the intermediate cities are built here, from the radial graph of
aura/network.py, with the same travel times, betweenness and demand premium, and passed to the model by
replacing its graph builder for the duration of one run.
"""
import random
import re
import sys
import statistics as st
from contextlib import contextmanager
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # project root
import aura.model as model_module
from aura import market
from aura.config import Config
from aura.model import AuraModel
from aura.network import _travel_minutes, build_transit_graph

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "sensitivity" / "cities"
FIG = ROOT / "sensitivity"
SEEDS = range(10)                       # Class 11: at least 10 Monte Carlo seeds per grid point
SHORTCUTS = range(0, 9)                 # 0 = radial; 8 = density of the small-world city
RULES = ("cournot_capped", "cournot")  # VeloGrid: the rule that knows the 750 threshold [D21] and the plain rule [D6]
BASE = Config(velogrid_controller="cournot", metromove_controller="cournot")

# same colours as analysis.py (one colour per entity, never re-cycled)
C = {"VeloGrid": "#2a6fdb", "MetroMove": "#c4473a", "consumers": "#1f9e6e", "small_world": "#e08a1e",
     "muted": "#777777"}
plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.25, "lines.linewidth": 2, "font.size": 9})


# ------------------------------------------------------------ 1. intermediate cities
def shortcut_order(cfg: Config, seed: int) -> list[tuple[int, int]]:
    """All links between outer hubs that the radial city does not have, in a random order
    fixed by the seed. Taking the first k gives nested cities (k+1 keeps the first k)."""
    radial = build_transit_graph(cfg.with_(topology="radial"))
    names = [h.name for h in cfg.hubs]
    pairs = [(i, j) for i in range(1, len(names)) for j in range(i + 1, len(names))
             if not radial.has_edge(names[i], names[j])]
    random.Random(seed).shuffle(pairs)
    return pairs


def intermediate_graph(cfg: Config, k: int, seed: int) -> nx.Graph:
    """Radial city + k shortcuts. Travel time, betweenness and demand premium are computed
    exactly as in aura/network.py (build_transit_graph)."""
    g = build_transit_graph(cfg.with_(topology="radial"))
    names = [h.name for h in cfg.hubs]
    for i, j in shortcut_order(cfg, seed)[:k]:
        g.add_edge(names[i], names[j], travel_min=_travel_minutes(i, j))
    btw = nx.betweenness_centrality(g, weight="travel_min", normalized=True)
    for n in g.nodes:
        g.nodes[n]["betweenness"] = btw[n]
        g.nodes[n]["demand_a"] = g.nodes[n]["base_demand_a"] * (1 + cfg.centrality_premium * btw[n])
    return g


@contextmanager
def city(graph: nx.Graph):
    """Give the next AuraModel this graph instead of the one it would build (aura/ unchanged)."""
    original = model_module.build_transit_graph
    model_module.build_transit_graph = lambda cfg: graph
    try:
        yield
    finally:
        model_module.build_transit_graph = original


def outcome(m: AuraModel, s: dict, **labels) -> dict:
    v, mm = s["totals"]["VeloGrid"], s["totals"]["MetroMove"]
    g = m.graph
    btw = nx.get_node_attributes(g, "betweenness")
    vel_equity = [market.equity_ratio({h: r["firms"]["VeloGrid"]["fleet"][h] for h in m.hubs}, m.cfg)
                  for r in m.history]
    moved = [float(re.search(r"moved (\d+)", r["firms"]["VeloGrid"]["guardrail"]).group(1))
             for r in m.history if r["firms"]["VeloGrid"]["guardrail"]]
    return {**labels,
            "edges": g.number_of_edges(), "density": round(nx.density(g), 3),
            "max_betweenness": round(max(btw.values()), 3), "trindade_betweenness": round(btw["Trindade"], 3),
            "avg_path_min": round(nx.average_shortest_path_length(g, weight="travel_min"), 1),
            "mean_demand_a": round(st.mean(m.demand_a.values()), 2),
            "profit_VeloGrid": v["cumulative_profit"], "profit_MetroMove": mm["cumulative_profit"],
            "consumer_surplus": s["cumulative_consumer_surplus"],
            "equity_market_final": s["final_equity_ratio_market"],
            "equity_VeloGrid_mean": round(st.mean(vel_equity), 3),
            "guardrail_weeks": v["guardrail_ticks"], "vehicles_moved_per_week": round(sum(moved) / len(m.history), 1),
            "penalty_weeks_VeloGrid": sum(1 for r in m.history if r["firms"]["VeloGrid"]["social_discount"]),
            "final_fleet_VeloGrid": v["final_fleet"],
            "switches": s["total_switches"], "assortativity_end": s["social_network"]["firm_assortativity_end"]}


def intermediate_cities() -> pd.DataFrame:
    rows = []
    for rule in RULES:
        for seed in SEEDS:
            cfg = BASE.with_(velogrid_controller=rule, seed=seed)
            for k in SHORTCUTS:
                with city(intermediate_graph(cfg, k, seed)):
                    m = AuraModel(cfg)
                    rows.append(outcome(m, m.run(), velogrid_rule=rule, city=f"radial + {k}", shortcuts=k, seed=seed))
            m = AuraModel(cfg.with_(topology="small_world"))
            rows.append(outcome(m, m.run(), velogrid_rule=rule, city="small-world", shortcuts=None, seed=seed))
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "cities.csv", index=False)
    return df


# ------------------------------------------------------------------ summaries
def summary(df: pd.DataFrame, by: list[str], cols: list[str]) -> pd.DataFrame:
    g = df.groupby(by, sort=False, dropna=False)
    out = g[cols].mean().round(3)
    for c in ("profit_VeloGrid", "profit_MetroMove", "consumer_surplus"):
        if c in cols:
            out[c + "_sd"] = g[c].std().round(0)
    return out


def pct(series: pd.Series, base: float) -> pd.Series:
    return 100 * (series / base - 1)


def figure(topo: pd.DataFrame) -> None:
    """Both panels use VeloGrid's capped rule (see the module docstring); the plain rule is in the CSV."""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.9))
    topo = topo[topo.velogrid_rule == "cournot_capped"]
    inter, sw = topo[topo.shortcuts.notna()], topo[topo.shortcuts.isna()]
    xt, xl = list(range(9)) + [9.6], [str(i) for i in range(9)] + ["small-\nworld"]

    # (a) centralisation: the busiest hub's share of shortest paths (betweenness), range over 10 seeds
    k = inter.groupby("shortcuts").max_betweenness
    a1.fill_between(k.mean().index, k.min(), k.max(), color=C["VeloGrid"], alpha=0.15, lw=0, label="range over 10 seeds")
    a1.plot(k.mean().index, k.mean(), color=C["VeloGrid"], marker="o", ms=5, label="mean")
    m = sw.max_betweenness
    a1.errorbar([9.6], [m.mean()], yerr=[[m.mean() - m.min()], [m.max() - m.mean()]], color=C["small_world"],
                marker="D", ms=7, capsize=3, lw=1.5)
    a1.set_xticks(xt, xl)
    a1.set(title="(a) How central the city is", xlabel="Shortcuts added to the radial city",
           ylabel="Betweenness of the busiest hub", ylim=(0, 1))
    a1.annotate("radial: Trindade on 92%\nof shortest paths", (0, 0.917), (1.2, 0.95), fontsize=7.5, va="top",
                arrowprops={"arrowstyle": "-", "color": C["muted"], "lw": 0.8})
    a1.annotate("same density (20 links),\nno single centre", (9.6, m.mean()), (6.3, 0.12), fontsize=7.5,
                arrowprops={"arrowstyle": "-", "color": C["muted"], "lw": 0.8})
    a1.legend(frameon=False, fontsize=7.5, loc="lower left")

    # (b) outcomes, % change against the radial city (k = 0), mean of 10 seeds
    base = inter[inter.shortcuts == 0]
    means = inter.groupby("shortcuts")[["profit_VeloGrid", "profit_MetroMove", "consumer_surplus"]].mean()
    series = {"profit_VeloGrid": ("VeloGrid profit", C["VeloGrid"], "o", "-"),
              "profit_MetroMove": ("MetroMove profit", C["MetroMove"], "s", "--"),
              "consumer_surplus": ("Consumer surplus", C["consumers"], "^", "-.")}
    for col, (lab, colour, mk, ls) in series.items():
        y = pct(means[col], base[col].mean())
        a2.plot(y.index, y, color=colour, marker=mk, ms=5, ls=ls, label=lab)
        a2.scatter([9.6], [pct(sw[col], base[col].mean()).mean()], color=colour, marker=mk, s=45, zorder=3,
                   edgecolors="white", linewidths=1.5)
    a2.axhline(0, color=C["muted"], lw=1)
    a2.set_xticks(xt, xl)
    a2.set(title="(b) Outcomes vs the radial city (mean of 10 seeds)", xlabel="Shortcuts added to the radial city",
           ylabel="Change vs radial (%)")
    a2.legend(frameon=False, fontsize=7.5, loc="lower left")

    fig.suptitle("Intermediate cities: rule-based firms (VeloGrid: Cournot capped at 750; MetroMove: Cournot), no LLM",
                 fontsize=9.5)
    fig.tight_layout()
    fig.savefig(FIG / "sensitivity_cities.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    topo = intermediate_cities()
    cols = ["edges", "max_betweenness", "trindade_betweenness", "avg_path_min", "mean_demand_a", "penalty_weeks_VeloGrid",
            "profit_VeloGrid", "profit_MetroMove", "consumer_surplus", "equity_market_final", "switches"]
    print("== intermediate cities (mean of 10 seeds) ==\n", summary(topo, ["velogrid_rule", "city"], cols).to_string())
    figure(topo)
    print(f"\nsaved {OUT / 'cities.csv'} and {FIG / 'sensitivity_cities.png'}")
