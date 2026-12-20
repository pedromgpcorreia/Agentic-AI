"""
Run one simulation and save its full trajectory.

Examples
  uv run python run.py                                   # VeloGrid = mock agent, radial city
  uv run python run.py --velogrid cournot                # rational benchmark
  uv run python run.py --backend openai                  # real LLM (needs .env)
  uv run python run.py --metromove llm --backend openai  # LLM vs LLM
  uv run python run.py --topology small_world --no-word-of-mouth
  uv run python run.py --board --backend openai --ticks 4     # with the strategy board [D15]
  uv run python run.py --board --shock-week 7 --backend openai  # board + mid-run cost shock [D19]
"""
import argparse
import json
import time
from pathlib import Path

from aura.config import Config
from aura.model import AuraModel


def parse() -> Config:
    p = argparse.ArgumentParser(description="Project Aura capstone - one run")
    p.add_argument("--topology", choices=["radial", "small_world"], default="radial")
    p.add_argument("--velogrid", choices=["llm", "cournot", "cournot_capped"], default="llm")
    p.add_argument("--metromove", choices=["llm", "cournot", "cournot_capped"], default="cournot")
    p.add_argument("--backend", choices=["mock", "openai"], default="mock")
    p.add_argument("--ticks", type=int, default=12)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--no-word-of-mouth", action="store_true")
    p.add_argument("--no-memory", action="store_true")
    p.add_argument("--no-guardrail", action="store_true")
    p.add_argument("--guardrail-all-firms", action="store_true", help="what-if: the equity guardrail binds MetroMove too [D26]")
    p.add_argument("--no-kill-switch", action="store_true")
    p.add_argument("--prompt", choices=["v1", "v2"], default="v2", help="LLM prompt version [D13]")
    p.add_argument("--no-json-reminder", action="store_true", help="drop the JSON reminder after tool results [D14]")
    add_board_args(p)
    a = p.parse_args()
    return Config(topology=a.topology, velogrid_controller=a.velogrid, metromove_controller=a.metromove,
                  llm_backend=a.backend, ticks=a.ticks, seed=a.seed,
                  word_of_mouth=not a.no_word_of_mouth, memory=not a.no_memory,
                  sdg_guardrail=not a.no_guardrail, guardrail_all_firms=a.guardrail_all_firms,
                  kill_switch=not a.no_kill_switch,
                  prompt_version=a.prompt, json_reminder=not a.no_json_reminder, **board_kwargs(a))


def add_board_args(p: argparse.ArgumentParser) -> None:
    """Switches of the strategy board and the cost shock [D15-D19] (shared with experiments.py)."""
    p.add_argument("--board", action="store_true", help="strategy board meets every --board-every weeks [D15]")
    p.add_argument("--board-every", type=int, default=4)
    p.add_argument("--board-process", choices=["sequential", "hierarchical"], default="sequential", help="[D18]")
    p.add_argument("--sdgs", type=int, nargs="+", default=[10, 11], help="SDGs reported in the brief [D17]")
    p.add_argument("--board-verbose", action="store_true", help="show the CrewAI log")
    p.add_argument("--shock-week", type=int, default=None, help="MetroMove subsidy + tighter cap from this week [D19]")


def board_kwargs(a: argparse.Namespace) -> dict:
    return dict(board=a.board, board_every=a.board_every, board_process=a.board_process,
                board_sdgs=tuple(a.sdgs), board_verbose=a.board_verbose, shock_week=a.shock_week)


def run_tag(cfg: Config) -> str:
    """File-name suffix for the board and the shock (empty for older-style runs)."""
    tag = ""
    if cfg.board:
        tag += "_board" + ("-hier" if cfg.board_process == "hierarchical" else "")
    if cfg.shock_week is not None:
        tag += f"_shock{cfg.shock_week}"
    return tag


def save_run(model: AuraModel, summary: dict, out_dir: Path, label: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{label}.json"
    path.write_text(json.dumps({"summary": summary, "trajectory": model.history}, indent=1, default=str))
    return path


def print_summary(s: dict) -> None:
    print(f"\nTopology: {s['config']['topology']} | ticks: {s['config']['ticks']} | seed: {s['config']['seed']}")
    for f, t in s["totals"].items():
        gap = t["cumulative_profit"] / t["cumulative_benchmark_profit"] - 1 if t["cumulative_benchmark_profit"] else 0
        print(f"  {f:9s} [{t['controller']:7s}] profit {t['cumulative_profit']:>10,.0f} "
              f"(vs best-response benchmark {gap:+.1%}) | fleet {t['final_fleet']:>6.0f} | "
              f"riders {t['final_riders']:>4d} | stockouts {t['stockouts']:>4d} | "
              f"fallbacks {t['fallback_ticks']} | guardrail {t['guardrail_ticks']} | "
              f"kill switch {t['kill_switch_ejected_at']}")
    if s.get("intervention_rate_velogrid") is not None:
        print(f"  VeloGrid weeks with a fixed-rule intervention: {s['intervention_rate_velogrid']:.0%}")
    if "board" in s:
        b = s["board"]
        print(f"  board: {b['meetings']} meetings ({', '.join(b['engines'])}) | {b['seconds']:.0f} s | "
              f"{b['tokens']} tokens | verifier rejections {b['verifier_rejections']} | "
              f"SDG breach -> recommendation changed {b['sdg_changed_recommendation']}/{b['meetings']} | "
              f"mean directive gap {b['mean_directive_gap']}")
    if "shock" in s:
        print(f"  shock at week {s['shock']['week']}: {s['shock']['before']} -> {s['shock']['after']}")
    sn = s["social_network"]
    print(f"  market equity ratio (final): {s['final_equity_ratio_market']:.2f} | switches: {s['total_switches']} | "
          f"firm assortativity {sn['firm_assortativity_start']:+.3f} -> {sn['firm_assortativity_end']:+.3f}")


if __name__ == "__main__":
    cfg = parse()
    t0 = time.time()
    model = AuraModel(cfg)
    summary = model.run()
    summary["runtime_s"] = round(time.time() - t0, 1)
    label = (f"{cfg.topology}_{cfg.velogrid_controller}-vs-{cfg.metromove_controller}_{cfg.llm_backend}"
             f"_prompt{cfg.prompt_version}{run_tag(cfg)}_seed{cfg.seed}_{time.strftime('%Y%m%d-%H%M%S')}")
    path = save_run(model, summary, Path("results"), label)
    print_summary(summary)
    print(f"\nTrajectory saved to {path} ({summary['runtime_s']} s)")
