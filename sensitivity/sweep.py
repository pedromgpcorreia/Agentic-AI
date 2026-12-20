"""Sensitivity analysis of the Aura model without the LLM (rule-based firms).

Design (ten Broeke et al. 2016): extended one-at-a-time (OAT) around the
baseline, 10 seeds per point (Lee et al. 2015: replications for stable means),
then Morris elementary-effects screening for interactions.
VeloGrid = Cournot capped at 750 (the informed rule), MetroMove = Cournot.
Run from the project root: uv run --with SALib python sensitivity/sweep.py <out_dir> [oat|morris|all]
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
from aura import market

SEEDS = range(10)
BASE = dict(velogrid_controller="cournot_capped", metromove_controller="cournot", topology="radial")

# parameter -> values (baseline value included); "both" = also run plain Cournot for VeloGrid
OAT = {
    "equity_threshold": [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80],
    "discount_threshold": [700, 725, 750, 775, 800],
    "social_discount": [0.05, 0.10, 0.15, 0.20, 0.25],
    "city_fleet_cap": [1150, 1250, 1400, 1550, 1700],
    "centrality_premium": [0.0, 0.1, 0.2, 0.3, 0.4],
    "entry_fleet_share": [0.25, 0.50, 0.75],
    "p_switch_social": [0.0, 0.15, 0.30, 0.45, 0.60],
    "p_switch_own": [0.0, 0.15, 0.30, 0.45, 0.60],
    "friends_per_commuter": [2, 4, 6, 8, 10],
    "cross_hub_friend_share": [0.0, 0.25, 0.50],
    "threshold_shift": [-0.15, -0.10, 0.0, 0.10, 0.20],   # moves U(0.2, 0.6) left/right
}
BOTH = {"discount_threshold", "social_discount", "city_fleet_cap"}


def make_cfg(param, value, seed, controller):
    kw = dict(BASE, seed=seed, velogrid_controller=controller)
    if param == "threshold_shift":
        kw.update(threshold_low=0.20 + value, threshold_high=0.60 + value)
    elif param is not None:
        kw[param] = value
    return Config(**kw)


def run(job):
    param, value, seed, controller = job
    cfg = make_cfg(param, value, seed, controller)
    m = AuraModel(cfg)
    s = m.run()
    v, mm = s["totals"]["VeloGrid"], s["totals"]["MetroMove"]
    h = m.history
    weeks_above = sum(1 for r in h if r["firms"]["VeloGrid"]["total_fleet"] > cfg.discount_threshold)
    moved = sum(int(mt.group(1)) for r in h
                if (mt := re.search(r"moved (\d+)", r["firms"]["VeloGrid"].get("guardrail") or "")))
    return {"param": param, "value": value, "seed": seed, "controller": controller,
            "profit_V": v["cumulative_profit"], "profit_M": mm["cumulative_profit"],
            "bench_plain_V": v["cumulative_benchmark_profit"],
            "bench_capped_V": v["cumulative_benchmark_capped_profit"],
            "final_fleet_V": v["final_fleet"], "riders_V": v["final_riders"],
            "riders_M": mm["final_riders"],
            "share_V": v["final_riders"] / max(1, v["final_riders"] + mm["final_riders"]),
            "stockouts_V": v["stockouts"], "stockouts_M": mm["stockouts"],
            "guardrail_weeks": v["guardrail_ticks"], "moved_vehicles": moved,
            "equity_market": s["final_equity_ratio_market"],
            "equity_V": h[-1]["regulator"].get("equity_ratio_velogrid"),
            "switches": s["total_switches"], "consumer_surplus": s["cumulative_consumer_surplus"],
            "assortativity": s["social_network"]["firm_assortativity_end"],
            "weeks_above_threshold_V": weeks_above}


def oat_jobs():
    jobs = []
    for p, vals in OAT.items():
        for val in vals:
            for s in SEEDS:
                jobs.append((p, val, s, "cournot_capped"))
                if p in BOTH:
                    jobs.append((p, val, s, "cournot"))
    return jobs


# Morris screening: 8 factors, ranges = OAT ranges
MORRIS = {
    "names": ["equity_threshold", "discount_threshold", "social_discount", "city_fleet_cap",
              "centrality_premium", "entry_fleet_share", "p_switch_social", "p_switch_own"],
    "bounds": [[0.5, 0.8], [700, 800], [0.05, 0.25], [1150, 1700], [0.0, 0.4], [0.25, 0.75],
               [0.0, 0.6], [0.0, 0.6]],
}


def morris_run(args):
    i, x, seed = args
    kw = dict(BASE, seed=seed)
    for n, val in zip(MORRIS["names"], x):
        kw[n] = int(round(val)) if n in ("discount_threshold", "city_fleet_cap") else float(val)
    s = AuraModel(Config(**kw)).run()
    v, mm = s["totals"]["VeloGrid"], s["totals"]["MetroMove"]
    return {"i": i, "seed": seed, "profit_V": v["cumulative_profit"], "profit_M": mm["cumulative_profit"],
            "equity_market": s["final_equity_ratio_market"], "switches": s["total_switches"],
            "share_V": v["final_riders"] / max(1, v["final_riders"] + mm["final_riders"]),
            "consumer_surplus": s["cumulative_consumer_surplus"]}


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    what = sys.argv[2] if len(sys.argv) > 2 else "all"
    t0 = time.time()
    with Pool() as pool:
        if what in ("oat", "all"):
            rows = pool.map(run, oat_jobs(), chunksize=4)
            pd.DataFrame(rows).to_csv(out / "oat.csv", index=False)
            print(f"oat: {len(rows)} runs, {time.time() - t0:.0f}s", flush=True)
        if what in ("morris", "all"):
            from SALib.sample import morris as ms
            from SALib.analyze import morris as ma
            prob = {"num_vars": len(MORRIS["names"]), "names": MORRIS["names"], "bounds": MORRIS["bounds"]}
            X = ms.sample(prob, N=20, num_levels=4, seed=1)
            jobs = [(i, x, s) for i, x in enumerate(X) for s in range(3)]
            rows = pd.DataFrame(pool.map(morris_run, jobs, chunksize=2))
            rows.to_csv(out / "morris_runs.csv", index=False)
            mean = rows.groupby("i").mean(numeric_only=True).sort_index()
            res = {}
            for y in ["profit_V", "profit_M", "equity_market", "switches", "share_V", "consumer_surplus"]:
                r = ma.analyze(prob, X, mean[y].to_numpy(), num_levels=4, seed=1)
                res[y] = {n: {"mu_star": float(a), "sigma": float(b)}
                          for n, a, b in zip(r["names"], r["mu_star"], r["sigma"])}
            (out / "morris.json").write_text(json.dumps(res, indent=1))
            print(f"morris: {len(rows)} runs, {time.time() - t0:.0f}s", flush=True)
