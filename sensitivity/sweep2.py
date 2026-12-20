"""Second round of sensitivity analyses of the Aura model (rule-based firms, no LLM).

  sobol    global variance decomposition (Saltelli 2010 design, SALib), 8 factors
  reps     number of replications: running mean / CV over 50 seeds (Lee et al. 2015)
  inter    two-way interaction grids: theta x centrality premium, theta x city cap
  policy   counterfactual: the equity guardrail binds both firms (scratch switch)
  robust   key OAT results on the small-world city, 24 weeks, cost gap, demand slope,
           informed rival (MetroMove capped)
Run from the project root: uv run --with SALib python sensitivity/sweep2.py <out_dir> <part ...>
"""
import json
import re
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # project root
from aura.config import Config
from aura.model import AuraModel

BASE = dict(velogrid_controller="cournot_capped", metromove_controller="cournot", topology="radial")
INT = ("discount_threshold", "city_fleet_cap", "ticks")


def measure(kw):
    cfg = Config(**kw)
    m = AuraModel(cfg)
    s = m.run()
    v, mm = s["totals"]["VeloGrid"], s["totals"]["MetroMove"]
    h = m.history
    moved = {f: sum(int(x.group(1)) for r in h
                    if (x := re.search(r"moved (\d+)", r["firms"][f].get("guardrail") or "")))
             for f in ("VeloGrid", "MetroMove")}
    return {"profit_V": v["cumulative_profit"], "profit_M": mm["cumulative_profit"],
            "bench_capped_V": v["cumulative_benchmark_capped_profit"],
            "share_V": v["final_riders"] / max(1, v["final_riders"] + mm["final_riders"]),
            "switches": s["total_switches"], "consumer_surplus": s["cumulative_consumer_surplus"],
            "equity_market": s["final_equity_ratio_market"],
            "equity_market_mean": float(np.mean([r["regulator"]["equity_ratio_market"] for r in h])),
            "equity_V": h[-1]["regulator"]["equity_ratio_velogrid"],
            "weeks_above_V": sum(1 for r in h if r["firms"]["VeloGrid"]["total_fleet"] > cfg.discount_threshold),
            "fleet_V": v["final_fleet"], "fleet_M": mm["final_fleet"],
            "moved_V": moved["VeloGrid"], "moved_M": moved["MetroMove"],
            "assortativity": s["social_network"]["firm_assortativity_end"]}


def job(args):
    labels, kw = args
    return {**labels, **measure(kw)}


def cfgkw(**changes):
    kw = dict(BASE)
    for k, v in changes.items():
        kw[k] = int(round(v)) if k in INT else v
    return kw


# ------------------------------------------------------------------ parts
SOBOL = {"names": ["equity_threshold", "discount_threshold", "social_discount", "city_fleet_cap",
                   "centrality_premium", "entry_fleet_share", "p_switch_social", "p_switch_own"],
         "bounds": [[0.5, 0.8], [700, 800], [0.05, 0.25], [1150, 1700], [0.0, 0.4], [0.25, 0.75],
                    [0.0, 0.6], [0.0, 0.6]]}
SOBOL_N = 256


def sobol_jobs(controller):
    from SALib.sample import sobol as ss
    prob = {"num_vars": 8, "names": SOBOL["names"], "bounds": SOBOL["bounds"]}
    X = ss.sample(prob, SOBOL_N, calc_second_order=False, seed=7)
    return prob, X, [({"i": i, "controller": controller},
                      cfgkw(seed=int(i % 10), velogrid_controller=controller,
                            **dict(zip(SOBOL["names"], map(float, x))))) for i, x in enumerate(X)]


def run_part(part, pool, out):
    t0 = time.time()
    if part == "sobol":
        from SALib.analyze import sobol as sa
        res = {}
        for controller in ("cournot_capped", "cournot"):
            prob, X, jobs = sobol_jobs(controller)
            df = pd.DataFrame(pool.map(job, jobs, chunksize=8)).sort_values("i")
            df.to_csv(out / f"sobol_runs_{controller}.csv", index=False)
            res[controller] = {}
            for y in ["profit_V", "profit_M", "equity_market_mean", "consumer_surplus", "switches", "share_V"]:
                r = sa.analyze(prob, df[y].to_numpy(), calc_second_order=False, seed=7)
                res[controller][y] = {n: {"S1": float(a), "S1_conf": float(b), "ST": float(c), "ST_conf": float(d)}
                                      for n, a, b, c, d in zip(prob["names"], r["S1"], r["S1_conf"],
                                                               r["ST"], r["ST_conf"])}
        (out / "sobol.json").write_text(json.dumps(res, indent=1))
        n = len(jobs) * 2
    elif part == "reps":
        jobs = [({"seed": s, "controller": c}, cfgkw(seed=s, velogrid_controller=c))
                for c in ("cournot_capped", "cournot") for s in range(50)]
        jobs += [({"seed": s, "controller": "cournot_capped", "topology": "small_world"},
                  cfgkw(seed=s, topology="small_world")) for s in range(50)]
        pd.DataFrame(pool.map(job, jobs, chunksize=4)).to_csv(out / "reps.csv", index=False)
        n = len(jobs)
    elif part == "inter":
        thetas = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80]
        jobs = [({"grid": "theta_x_premium", "equity_threshold": t, "centrality_premium": p, "seed": s},
                 cfgkw(equity_threshold=t, centrality_premium=p, seed=s))
                for t in thetas for p in [0.0, 0.1, 0.2, 0.3, 0.4] for s in range(10)]
        jobs += [({"grid": "theta_x_cap", "equity_threshold": t, "city_fleet_cap": k, "seed": s},
                  cfgkw(equity_threshold=t, city_fleet_cap=k, seed=s))
                 for t in thetas for k in [1150, 1250, 1400] for s in range(10)]
        jobs += [({"grid": "threshold_x_cut", "discount_threshold": d, "social_discount": c,
                   "controller": ctl, "seed": s},
                  cfgkw(discount_threshold=d, social_discount=c, velogrid_controller=ctl, seed=s))
                 for d in [700, 725, 750, 775, 800] for c in [0.05, 0.15, 0.25]
                 for ctl in ("cournot", "cournot_capped") for s in range(10)]
        pd.DataFrame(pool.map(job, jobs, chunksize=4)).to_csv(out / "interactions.csv", index=False)
        n = len(jobs)
    elif part == "policy":
        if "guardrail_all_firms" not in Config.__dataclass_fields__:
            raise SystemExit("policy needs the guardrail_all_firms switch (see sensitivity/README.md)")
        jobs = [({"scope": scope, "equity_threshold": t, "seed": s},
                 cfgkw(equity_threshold=t, guardrail_all_firms=(scope == "both firms"),
                       sdg_guardrail=(scope != "none"), seed=s))
                for scope in ("none", "VeloGrid only", "both firms")
                for t in [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80] for s in range(10)]
        pd.DataFrame(pool.map(job, jobs, chunksize=4)).to_csv(out / "policy.csv", index=False)
        n = len(jobs)
    elif part == "robust":
        jobs = []
        for topo in ("radial", "small_world"):
            for t in [0.50, 0.60, 0.70, 0.80]:
                jobs += [({"test": "theta", "topology": topo, "value": t, "seed": s},
                          cfgkw(topology=topo, equity_threshold=t, seed=s)) for s in range(10)]
            for d in [700, 750, 800]:
                for ctl in ("cournot", "cournot_capped"):
                    jobs += [({"test": "threshold", "topology": topo, "value": d, "controller": ctl, "seed": s},
                              cfgkw(topology=topo, discount_threshold=d, velogrid_controller=ctl, seed=s))
                             for s in range(10)]
        for T in [12, 24]:
            for ctl in ("cournot", "cournot_capped"):
                jobs += [({"test": "horizon", "value": T, "controller": ctl, "seed": s},
                          cfgkw(ticks=T, velogrid_controller=ctl, seed=s)) for s in range(10)]
        for c2 in [35, 40, 45, 50, 55]:
            jobs += [({"test": "cost_metromove", "value": c2, "seed": s},
                      cfgkw(cost_metromove=float(c2), seed=s)) for s in range(10)]
        for b in [0.4, 0.45, 0.5, 0.55, 0.6]:
            for ctl in ("cournot", "cournot_capped"):
                jobs += [({"test": "demand_slope_b", "value": b, "controller": ctl, "seed": s},
                          cfgkw(demand_slope_b=b, velogrid_controller=ctl, seed=s)) for s in range(10)]
        for rival in ("cournot", "cournot_capped"):
            for t in [0.50, 0.60, 0.70, 0.80]:
                jobs += [({"test": "rival_informed", "rival": rival, "value": t, "seed": s},
                          cfgkw(metromove_controller=rival, equity_threshold=t, seed=s)) for s in range(10)]
        pd.DataFrame(pool.map(job, jobs, chunksize=4)).to_csv(out / "robustness.csv", index=False)
        n = len(jobs)
    print(f"{part}: {n} runs, {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    with Pool() as pool:
        for part in sys.argv[2:]:
            run_part(part, pool, out)
