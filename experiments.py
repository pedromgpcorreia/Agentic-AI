"""
Validation experiments (Class 11 'three-layer pyramid', layers 2 and 3).

  consistency - same inputs, N runs of the agentic pipeline: Decision Flip Rate,
                coefficient of variation, schema compliance, fallback rate   [layer 2]
  topology    - radial vs small-world over M seeds (ABM sensitivity)          [brief 2.2.3]
  ablation    - switch one component off at a time (memory, word of mouth,
                guardrail, kill switch) and compare with the full model       [layer 3]

Examples
  uv run python experiments.py consistency --runs 3 --backend openai
  uv run python experiments.py topology --seeds 10
  uv run python experiments.py ablation --seeds 5 --backend openai
  uv run python experiments.py ablation --seeds 1 --repeats 2 --variants no_memory no_guardrail --backend openai
  uv run python experiments.py consistency --runs 3 --board --backend openai     # full pipeline [D15]
"""
import argparse
import json
import statistics as st
import time
from collections import Counter
from pathlib import Path

import pandas as pd

from aura.config import Config
from aura.model import AuraModel
from run import add_board_args, board_kwargs, run_tag

OUT = Path("results")
STAMP = time.strftime("%Y%m%d-%H%M%S")


_counter = 0


def run_one(cfg: Config, label: str) -> tuple[AuraModel, dict]:
    """Run and save the full trajectory (evidence of reproducibility).
    `label` names the experiment and variant in the file name, e.g. 'ablation-no_memory'."""
    global _counter
    _counter += 1
    m = AuraModel(cfg)
    summary = m.run()
    d = OUT / "trajectories"
    d.mkdir(parents=True, exist_ok=True)
    name = (f"{STAMP}_{_counter:03d}_{label}_{cfg.topology}_{cfg.velogrid_controller}-vs-{cfg.metromove_controller}"
            f"_{cfg.llm_backend}_prompt{cfg.prompt_version}{run_tag(cfg)}_seed{cfg.seed}.json")
    (d / name).write_text(json.dumps({"summary": summary, "trajectory": m.history}, indent=1, default=str))
    return m, summary


def row(summary: dict, **labels) -> dict:
    v, m = summary["totals"]["VeloGrid"], summary["totals"]["MetroMove"]
    return {**labels,
            "profit_VeloGrid": v["cumulative_profit"], "profit_MetroMove": m["cumulative_profit"],
            "riders_VeloGrid": v["final_riders"], "stockouts_VeloGrid": v["stockouts"],
            "consumer_surplus": summary["cumulative_consumer_surplus"],
            "equity_market": summary["final_equity_ratio_market"],
            "switches": summary["total_switches"],
            "assortativity_end": summary["social_network"]["firm_assortativity_end"],
            "fallbacks": v["fallback_ticks"], "kill_switch": v["kill_switch_ejected_at"],
            "benchmark_VeloGrid": v["cumulative_benchmark_profit"],
            "benchmark_capped_VeloGrid": v["cumulative_benchmark_capped_profit"]}


def cv(xs: list[float]) -> float:
    return st.pstdev(xs) / st.mean(xs) if xs and st.mean(xs) else 0.0


# ------------------------------------------------------------------ layer 2
def consistency(base: Config, runs: int) -> None:
    """Identical inputs (same seed!) -> any difference comes from the LLM."""
    models = [run_one(base, f"consistency-run{i + 1}")[0] for i in range(runs)]
    ticks, hubs = base.ticks, models[0].hubs

    def direction(m, t, h):
        info = m.history[t]["firms"]["VeloGrid"]["info"]
        if "best_response" not in info:
            return "fallback"
        q, br = float(info["decision"]["fleet"].get(h, 0)), info["best_response"][h]
        if abs(q - br) <= 0.05 * max(br, 1):
            return "at_BR"
        return "above_BR" if q > br else "below_BR"

    flips = sum(1 for t in range(ticks) for h in hubs
                if len({direction(m, t, h) for m in models}) > 1)
    decisions = runs * ticks
    fallbacks = sum(1 for m in models for r in m.history if "fallback" in r["firms"]["VeloGrid"]["info"]["controller"])
    repairs = sum(r["firms"]["VeloGrid"]["info"].get("trace", {}).get("repairs", 0) for m in models for r in m.history)
    totals_by_tick = [[m.history[t]["firms"]["VeloGrid"]["total_fleet"] for m in models] for t in range(ticks)]
    profits = [sum(r["firms"]["VeloGrid"]["profit"] for r in m.history) for m in models]
    tokens = sum(r["firms"]["VeloGrid"]["info"].get("trace", {}).get("tokens", 0) for m in models for r in m.history)
    secs = [r["firms"]["VeloGrid"]["info"].get("trace", {}).get("seconds", 0) for m in models for r in m.history]
    result = {
        "runs": runs, "backend": base.llm_backend, "topology": base.topology,
        "decision_flip_rate": round(flips / (ticks * len(hubs)), 3),
        "cv_total_fleet_mean": round(st.mean(cv(x) for x in totals_by_tick), 4),
        "cv_cumulative_profit": round(cv(profits), 4),
        "schema_compliance_first_try": round(1 - (repairs + fallbacks) / decisions, 3),
        "fallback_rate": round(fallbacks / decisions, 3),
        "kill_switch_runs": sum(1 for m in models if m.controllers["VeloGrid"].kill.ejected_at),
        "tokens_total": tokens,
        "seconds_per_decision": round(st.mean(secs), 1) if secs else 0,
        "cumulative_profit_per_run": profits,
    }
    if base.board:                                   # the full orchestration pipeline [D15-D20]
        meets = [[r["board"] for r in m.history if "board" in r] for m in models]
        rec = [[mt["outputs"]["partner"]["recommended_total_fleet"] for mt in ms] for ms in meets]
        result["board"] = {
            "meetings_per_run": len(meets[0]),
            "engines": [[mt["engine"] for mt in ms] for ms in meets],
            "verifier_rejections_total": sum(sum(mt["verifier_rejections"].values()) for ms in meets for mt in ms),
            "fallback_meetings": sum(1 for ms in meets for mt in ms if mt["error"]),
            "sdg_breach_meetings": sum(1 for ms in meets for mt in ms if mt["sdg_breach"]),
            "sdg_changed_recommendation": sum(1 for ms in meets for mt in ms if mt["sdg_changed_recommendation"]),
            "recommended_total_by_meeting": rec,
            "cv_recommended_total_mean": round(st.mean(cv(list(x)) for x in zip(*rec)), 4) if rec and rec[0] else None,
            "seconds_per_meeting": round(st.mean(mt["seconds"] for ms in meets for mt in ms), 1),
            "tokens_total": sum(mt["tokens"] for ms in meets for mt in ms),
            "mean_directive_gap": [m.summary()["board"]["mean_directive_gap"] for m in models],
        }
    OUT.mkdir(exist_ok=True)
    (OUT / f"consistency_{base.llm_backend}_{base.topology}{run_tag(base)}_{STAMP}.json").write_text(
        json.dumps(result, indent=1))
    print(json.dumps(result, indent=1))
    if base.llm_backend == "mock":
        print("\nNOTE: the mock agent is deterministic, so flip rate 0 is expected. Use --backend openai.")


# ------------------------------------------------------------ sensitivity
def topology(base: Config, seeds: int) -> None:
    rows = [row(run_one(base.with_(topology=t, seed=s), f"topology-{t}")[1], topology=t, seed=s)
            for t in ("radial", "small_world") for s in range(seeds)]
    df = pd.DataFrame(rows)
    out = OUT / f"topology_sweep_{base.velogrid_controller}_{base.llm_backend}{run_tag(base)}_{STAMP}.csv"
    df.to_csv(out, index=False)                    # one file per call: the Cournot sweep is not overwritten
    print(df.groupby("topology").agg(["mean", "std"]).drop(columns="seed").round(1).T.to_string())
    print(f"saved {out}")


def ablation(base: Config, seeds: int, only: list[str] | None = None, repeats: int = 1) -> None:
    """All variants (or `only` some of them) x seeds 0..seeds-1 x `repeats` runs with the same seed
    (same seed = any difference between repeats comes from the LLM)."""
    variants = {"full": {}, "no_memory": {"memory": False}, "no_word_of_mouth": {"word_of_mouth": False},
                "no_guardrail": {"sdg_guardrail": False},
                # no_kill_switch left out: the switch never fired in real runs, so that
                # variant would only repeat "full" (the switch is verified in tests/)
                "prompt_v1": {"prompt_version": "v1"},
                "cournot_benchmark": {"velogrid_controller": "cournot"},
                # [D21] the same rule when it also respects the 750 fare-cut threshold
                "cournot_capped_benchmark": {"velogrid_controller": "cournot_capped"}}
    if only:
        unknown = set(only) - set(variants)
        if unknown:
            raise SystemExit(f"unknown variants {sorted(unknown)}; choose from {sorted(variants)}")
        variants = {k: v for k, v in variants.items() if k in only}
    rows = [row(run_one(base.with_(seed=s, **chg), f"ablation-{name}-rep{r + 1}")[1], variant=name, seed=s, repeat=r + 1)
            for name, chg in variants.items() for s in range(seeds) for r in range(repeats)]
    df = pd.DataFrame(rows)
    out = OUT / f"ablation_{STAMP}.csv"            # one file per call: earlier results are never overwritten
    df.to_csv(out, index=False)
    print(df.groupby("variant").mean(numeric_only=True).drop(columns=["seed", "repeat"]).round(1).to_string())
    print(f"saved {out}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("experiment", choices=["consistency", "topology", "ablation"])
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--seeds", type=int, default=10)
    p.add_argument("--backend", choices=["mock", "openai"], default="mock")
    p.add_argument("--topology", choices=["radial", "small_world"], default="radial")
    p.add_argument("--velogrid", choices=["llm", "cournot", "cournot_capped"], default="llm")
    p.add_argument("--metromove", choices=["llm", "cournot", "cournot_capped"], default="cournot")
    p.add_argument("--ticks", type=int, default=12)
    p.add_argument("--prompt", choices=["v1", "v2"], default="v2")
    p.add_argument("--variants", nargs="+", help="ablation only: run just these variants, e.g. full no_memory")
    p.add_argument("--repeats", type=int, default=1, help="ablation only: runs per variant and seed")
    p.add_argument("--graph-seed", type=int, default=None,
                   help="fix the small-world graph for every run (default: one graph per run seed) [D4]")
    add_board_args(p)
    a = p.parse_args()
    OUT.mkdir(exist_ok=True)
    cfg = Config(llm_backend=a.backend, topology=a.topology, ticks=a.ticks,
                 velogrid_controller=a.velogrid, metromove_controller=a.metromove,
                 prompt_version=a.prompt, graph_seed=a.graph_seed, **board_kwargs(a))
    {"consistency": lambda: consistency(cfg, a.runs),
     "topology": lambda: topology(cfg, a.seeds),
     "ablation": lambda: ablation(cfg, a.seeds, a.variants, a.repeats)}[a.experiment]()
