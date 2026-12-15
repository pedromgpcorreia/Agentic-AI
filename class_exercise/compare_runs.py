"""
compare_runs.py — tabela das execuções gravadas em runs/ (para o caderno de laboratório).

    uv run compare_runs.py
"""
import json
from pathlib import Path


def main() -> None:
    rows = []
    for run in sorted(Path("runs").glob("*/")):
        try:
            m = json.loads((run / "metrics.json").read_text())
            out = json.loads((run / "task_outputs.json").read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        quant = out.get("2_quant_strategy") or {}
        audit = out.get("3_risk_audit") or {}
        usage = m.get("token_usage", {})
        rows.append([
            run.name,
            m.get("process", "?"),
            m.get("scenario", "?"),
            f'{m.get("wall_clock_seconds", "?")}',
            f'{usage.get("total_tokens", "?")}',
            f'{usage.get("successful_requests", "?")}',
            f'{quant.get("recommended_fleet_q1", "?") if isinstance(quant, dict) else "texto"}',
            f'{audit.get("constrained_optimal_q1", "?") if isinstance(audit, dict) else "texto"}',
            f'{audit.get("threshold_cliff_detected", "?") if isinstance(audit, dict) else "?"}',
            "/".join(str(v) for v in m.get("guardrail_rejections", {}).values()) or "-",
        ])
    if not rows:
        print("Ainda não há execuções em runs/.")
        return
    header = ["run", "topologia", "cenário", "segundos", "tokens", "pedidos",
              "q1 Cournot", "q1 regulado", "cliff?", "rejeições Q/C"]
    widths = [max(len(str(r[i])) for r in rows + [header]) for i in range(len(header))]
    line = lambda r: " | ".join(str(c).ljust(w) for c, w in zip(r, widths))
    print(line(header))
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(line(r))


if __name__ == "__main__":
    main()
