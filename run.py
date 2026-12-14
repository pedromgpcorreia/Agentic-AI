"""
Run one simulation and save its full trajectory.

Examples
  uv run python run.py                                   # VeloGrid = mock agent, radial city
  uv run python run.py --velogrid cournot                # rational benchmark
  uv run python run.py --backend openai                  # real LLM (needs .env)
  uv run python run.py --metromove llm --backend openai  # LLM vs LLM
  uv run python run.py --topology small_world --no-word-of-mouth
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
    p.add_argument("--velogrid", choices=["llm", "cournot"], default="llm")
    p.add_argument("--metromove", choices=["llm", "cournot"], default="cournot")
    p.add_argument("--backend", choices=["mock", "openai"], default="mock")
    p.add_argument("--ticks", type=int, default=12)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--no-word-of-mouth", action="store_true")
    p.add_argument("--no-memory", action="store_true")
    p.add_argument("--no-guardrail", action="store_true")
    p.add_argument("--no-kill-switch", action="store_true")
    p.add_argument("--prompt", choices=["v1", "v2"], default="v2", help="LLM prompt version [D13]")
    p.add_argument("--no-json-reminder", action="store_true", help="drop the JSON reminder after tool results [D14]")
    a = p.parse_args()
    return Config(topology=a.topology, velogrid_controller=a.velogrid, metromove_controller=a.metromove,
                  llm_backend=a.backend, ticks=a.ticks, seed=a.seed,
                  word_of_mouth=not a.no_word_of_mouth, memory=not a.no_memory,
                  sdg_guardrail=not a.no_guardrail, kill_switch=not a.no_kill_switch,
                  prompt_version=a.prompt, json_reminder=not a.no_json_reminder)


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
             f"_prompt{cfg.prompt_version}_seed{cfg.seed}_{time.strftime('%Y%m%d-%H%M%S')}")
    path = save_run(model, summary, Path("results"), label)
    print_summary(summary)
    print(f"\nTrajectory saved to {path} ({summary['runtime_s']} s)")
