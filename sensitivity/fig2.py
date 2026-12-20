import sys, json
import numpy as np, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
src, dst = sys.argv[1], sys.argv[2]
fig, ax = plt.subplots(2, 3, figsize=(16, 9.5))
# 1 replications
a = ax[0, 0]; r = pd.read_csv(f"{src}/reps.csv"); r["topology"] = r["topology"].fillna("radial")
for (c, t), g in r.groupby(["controller", "topology"]):
    x = g.sort_values("seed").profit_V.to_numpy(); n = np.arange(1, len(x) + 1)
    rm = np.cumsum(x) / n; a.plot(n, 100 * (rm / x.mean() - 1), label=f"{c}, {t} (CV {100*x.std(ddof=1)/x.mean():.1f}%)")
a.axhspan(-0.5, 0.5, color="grey", alpha=.15); a.axvline(10, ls=":", c="k"); a.axvline(3, ls=":", c="r")
a.set_title("Replications: running mean of VeloGrid profit\n(rule-based firms; LLM runs: CV 4.1% between identical runs)")
a.set_xlabel("number of seeds"); a.set_ylabel("deviation from 50-seed mean (%)"); a.legend(fontsize=7)
# 2 sobol
a = ax[0, 1]; s = json.load(open(f"{src}/sobol.json"))["cournot_capped"]
outs = [("profit_V", "VeloGrid profit"), ("equity_market_mean", "market equity"), ("consumer_surplus", "consumer surplus"), ("share_V", "VeloGrid rider share")]
names = list(s["profit_V"]); y = np.arange(len(names)); w = 0.2
for k, (o, lab) in enumerate(outs):
    a.barh(y + (k - 1.5) * w, [s[o][n]["ST"] for n in names], w, xerr=[s[o][n]["ST_conf"] for n in names], label=lab)
a.set_yticks(y, names); a.set_xlabel("total Sobol index S_T"); a.set_title("Sobol global sensitivity (2,560 runs, capped rule)"); a.legend(fontsize=7)
# 3,4 policy
p = pd.read_csv(f"{src}/policy.csv").groupby(["scope", "equity_threshold"]).mean(numeric_only=True)
a = ax[0, 2]
for sc, col in [("none", "#999"), ("VeloGrid only", "#5b4bb7"), ("both firms", "#16a085")]:
    d = p.loc[sc]; a.plot(d.index, d.equity_market_mean, marker="o", label=f"guardrail: {sc}", color=col)
a.plot([0.5, 0.8], [0.5, 0.8], ls=":", c="k", label="target θ"); a.set_title("Who must the equity rule bind?")
a.set_xlabel("equity minimum θ"); a.set_ylabel("market equity ratio (mean of 12 weeks)"); a.legend(fontsize=8)
a = ax[1, 0]; base = p.loc["none"].iloc[0]
for sc, ls in [("VeloGrid only", "--"), ("both firms", "-")]:
    d = p.loc[sc]
    for col, lab, c in [("profit_V", "VeloGrid", "#5b4bb7"), ("profit_M", "MetroMove", "#888"), ("consumer_surplus", "consumers", "#e67e22")]:
        a.plot(d.index, 100 * (d[col] / base[col] - 1), ls=ls, marker=".", color=c, label=f"{lab} ({sc})")
a.axhline(0, c="k", lw=.5); a.set_title("Cost of the equity rule vs no rule"); a.set_xlabel("θ"); a.set_ylabel("change vs no guardrail (%)"); a.legend(fontsize=7, loc="lower left")
# 5 theta x premium
i = pd.read_csv(f"{src}/interactions.csv"); a = ax[1, 1]
pv = i[i.grid == "theta_x_premium"].pivot_table(index="equity_threshold", columns="centrality_premium", values="profit_V")
cost = 100 * (pv / pv.iloc[0] - 1); im = a.imshow(cost.values, cmap="Purples_r", aspect="auto")
a.set_xticks(range(len(cost.columns)), cost.columns); a.set_yticks(range(len(cost.index)), cost.index)
for (r_, c_), v in np.ndenumerate(cost.values): a.text(c_, r_, f"{v:.1f}", ha="center", va="center", fontsize=8, color="w" if v < -6 else "k")
a.set_xlabel("centrality premium"); a.set_ylabel("θ"); a.set_title("Cost of θ (% vs θ=0.50) grows with centrality")
# 6 threshold x cut
a = ax[1, 2]; c = i[i.grid == "threshold_x_cut"].pivot_table(index="social_discount", columns=["discount_threshold", "controller"], values="profit_V")
gap = pd.DataFrame({d: 100 * (c[(d, "cournot")] / c[(d, "cournot_capped")] - 1) for d in sorted({k[0] for k in c.columns})})
im = a.imshow(gap.values, cmap="Reds_r", aspect="auto"); a.set_xticks(range(gap.shape[1]), [int(x) for x in gap.columns]); a.set_yticks(range(gap.shape[0]), gap.index)
for (r_, c_), v in np.ndenumerate(gap.values): a.text(c_, r_, f"{v:.0f}%", ha="center", va="center", fontsize=9, color="w" if v < -20 else "k")
a.set_xlabel("fare-cut threshold"); a.set_ylabel("size of the fare cut"); a.set_title("Textbook vs capped Cournot (% profit gap)\nthe trap needs a threshold below ~777")
fig.suptitle("Aura sensitivity analysis, round 2 — rule-based firms, 10 seeds per point unless stated", fontsize=11)
fig.tight_layout(); fig.savefig(f"{dst}/sensitivity_round2.png", dpi=150); print("ok")
