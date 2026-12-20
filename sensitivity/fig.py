import sys, json
import pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
src, dst = sys.argv[1], sys.argv[2]
d = pd.read_csv(f"{src}/oat.csv")
m = json.load(open(f"{src}/morris.json"))
def s(p, c="cournot_capped", y="profit_V"):
    x = d[(d.param == p) & (d.controller == c)].groupby("value")[y]
    return x.mean() / 1000 if y.startswith("profit") else x.mean(), x.std() / 1000 if y.startswith("profit") else x.std()
fig, ax = plt.subplots(2, 3, figsize=(15, 8.5))
# 1 equity threshold
a = ax[0, 0]; mu, sd = s("equity_threshold"); a.errorbar(mu.index, mu, sd, marker="o", label="VeloGrid", color="#5b4bb7")
mu2, _ = s("equity_threshold", y="profit_M"); a.plot(mu2.index, mu2, marker="s", label="MetroMove", color="#888")
a.axvline(0.60, ls=":", c="k"); a.set_title("Equity minimum θ: cost of the SDG rule"); a.set_xlabel("θ"); a.set_ylabel("12-week profit (k€)"); a.legend()
# 2 discount threshold
a = ax[0, 1]
for c, lab, col in [("cournot", "textbook Cournot", "#c0392b"), ("cournot_capped", "Cournot capped", "#27ae60")]:
    mu, sd = s("discount_threshold", c); a.errorbar(mu.index, mu, sd, marker="o", label=lab, color=col)
a.axvline(776.7, ls="--", c="grey"); a.text(778, a.get_ylim()[0] + 5, "unconstrained\nCournot fleet ≈ 777", fontsize=8)
a.set_title("Fare-cut threshold: where the '750 trap' exists"); a.set_xlabel("threshold (vehicles)"); a.set_ylabel("VeloGrid 12-week profit (k€)"); a.legend()
# 3 city cap
a = ax[0, 2]
mu, _ = s("city_fleet_cap"); a.plot(mu.index, mu, marker="o", label="VeloGrid (capped rule)", color="#5b4bb7")
mu, _ = s("city_fleet_cap", y="profit_M"); a.plot(mu.index, mu, marker="s", label="MetroMove", color="#888")
cs = d[(d.param == "city_fleet_cap") & (d.controller == "cournot_capped")].groupby("value").consumer_surplus.mean() / 1000
a2 = a.twinx(); a2.plot(cs.index, cs, ls="--", c="#e67e22", label="consumer surplus"); a2.set_ylabel("consumer surplus (k€)", color="#e67e22")
a.set_title("City cap: tighter cap → firms gain, riders lose"); a.set_xlabel("cap (vehicles, both firms)"); a.set_ylabel("12-week profit (k€)"); a.legend(loc="center right")
# 4 centrality premium
a = ax[1, 0]; mu, sd = s("centrality_premium"); a.errorbar(mu.index, mu, sd, marker="o", color="#5b4bb7", label="VeloGrid profit")
eq = d[(d.param == "centrality_premium")].groupby("value").equity_market.mean()
a2 = a.twinx(); a2.plot(eq.index, eq, ls="--", marker="^", c="#16a085", label="market equity"); a2.set_ylabel("market equity ratio", color="#16a085")
a.set_title("Centrality premium: more profit, less equity"); a.set_xlabel("premium on betweenness"); a.set_ylabel("12-week profit (k€)")
# 5 word of mouth
a = ax[1, 1]
for p, lab, col in [("p_switch_own", "own stockout p", "#2c3e50"), ("p_switch_social", "word-of-mouth p", "#8e44ad")]:
    x = d[d.param == p].groupby("value").switches.mean(); a.plot(x.index, x, marker="o", label=lab, color=col)
a.set_title("Switching: own experience dominates word of mouth"); a.set_xlabel("switch probability"); a.set_ylabel("total switches (12 weeks)"); a.legend()
# 6 Morris
a = ax[1, 2]; r = m["profit_V"]; names = sorted(r, key=lambda n: r[n]["mu_star"])
a.barh(names, [r[n]["mu_star"] / 1000 for n in names], color="#5b4bb7", label="μ* (importance)")
a.barh(names, [r[n]["sigma"] / 1000 for n in names], color="none", edgecolor="k", hatch="//", label="σ (interactions / non-linearity)")
a.set_title("Morris screening, VeloGrid profit"); a.set_xlabel("k€"); a.legend(fontsize=8)
fig.suptitle("Aura sensitivity analysis — rule-based firms (VeloGrid: Cournot capped; MetroMove: Cournot), radial city, 10 seeds per point (OAT), 20 Morris trajectories × 3 seeds", fontsize=10)
fig.tight_layout(); fig.savefig(f"{dst}/sensitivity_overview.png", dpi=150)
print("ok")
