"""
crew_pipeline.py — Project Aura: equipa de 4 agentes para a entrada da VeloGrid no Porto-Norte.

Correr:
    uv run crew_pipeline.py

Variáveis no .env (ou na linha de comandos) que controlam as experiências:
    CREW_PROCESS = sequential | hierarchical   (experiência de topologia, Fase 3)
    AURA_SCENARIO = base | shock               (choque de subsídio e teto, Fase 4)
    HUMAN_REVIEW = 0 | 1                       (extensão 1: aprovação humana do memo)

Cada execução grava os resultados em runs/<data>_<topologia>_<cenário>/.
"""
import json
import os
import time
from datetime import datetime
from pathlib import Path

from crewai import Agent, Crew, Process, Task

from guardrails import FEEDBACK, check_audit, check_quant, parse_model
from llm_config import get_crew_llm
from schemas import MarketBrief, QuantitativeStrategy, RiskAudit
from tools import (
    best_regulated_fleet_finder,
    cournot_equilibrium_solver,
    regulatory_and_retaliation_simulator,
)

# ---------------------------------------------------------------------------
# Cenários (Fase 4: o choque só muda o texto do dossier, nunca prompts ou tools)
# ---------------------------------------------------------------------------
BASE_DOSSIER = """
VeloGrid Mobility is evaluating entry into Porto-North against incumbent MetroMove.
Econometric studies show linear inverse demand P = 140 - 0.05*(q1 + q2).
VeloGrid marginal cost c1 = 35 EUR/vehicle-month; MetroMove marginal cost c2 = 45 EUR/vehicle-month.
City Ordinance 2026-14 caps total shared vehicles at 1,400 units across both firms, and imposes a
mandatory 15% fare discount on any operator deploying more than 750 vehicles.
"""

SHOCK_UPDATE = """
BREAKING UPDATE: MetroMove has received a green-fleet municipal subsidy lowering its marginal cost
from c2 = 45 EUR to c2 = 22 EUR, and the city has tightened the combined fleet cap from 1,400 to
1,150 vehicles.
"""

SCENARIOS = {"base": BASE_DOSSIER, "shock": BASE_DOSSIER + SHOCK_UPDATE}

# Quantas vezes o guardrail rejeitou cada agente (vai para metrics.json)
GUARDRAIL_REJECTIONS = {"quant": 0, "critic": 0}


def build_aura_crew(process: Process = Process.sequential, human_review: bool = False) -> Crew:
    # Temperaturas diferentes por papel (slide "Modularity & Heterogeneous Tooling")
    llm_research = get_crew_llm(temperature=0.2)
    llm_quant = get_crew_llm(temperature=0.0)
    llm_critic = get_crew_llm(temperature=0.2)
    llm_partner = get_crew_llm(temperature=0.3)

    # -------------------------------- Agentes --------------------------------
    researcher = Agent(
        role="Urban Mobility Market Intelligence Analyst",
        goal="Extract exact economic parameters and municipal regulations from field dossiers.",
        backstory=(
            "Senior industrial organization researcher specializing in European transport "
            "markets. When a dossier contains an update, the most recent figures always win."
        ),
        llm=llm_research,
        verbose=True,
    )

    quant_strategist = Agent(
        role="Game-Theoretic Pricing & Fleet Strategist",
        goal="Compute exact Nash equilibrium fleet sizes and profits using deterministic solvers.",
        backstory=(
            "PhD economist trained in Cournot/Bertrand oligopoly models. Never does arithmetic "
            "in its head: every number it reports comes from a tool call."
        ),
        tools=[cournot_equilibrium_solver],
        llm=llm_quant,
        verbose=True,
    )

    risk_critic = Agent(
        role="Regulatory Compliance & Competitive Risk Auditor",
        goal=(
            "Stress-test proposed strategies against municipal fleet caps, social discounts "
            "and price wars, and find the best strategy once regulation is applied."
        ),
        backstory=(
            "Former municipal transport regulator and adversarial red-team strategist. "
            "Assumes the quant's recommendation is wrong until a simulation proves otherwise."
        ),
        tools=[regulatory_and_retaliation_simulator, best_regulated_fleet_finder],
        llm=llm_critic,
        verbose=True,
    )

    managing_partner = Agent(
        role="Managing Partner, Strategic Advisory",
        goal="Synthesize economic modeling and risk audits into an executive board recommendation.",
        backstory=(
            "Veteran strategy consultant known for crisp, actionable, risk-adjusted memos. "
            "Only uses numbers that appear in the team's upstream outputs."
        ),
        llm=llm_partner,
        verbose=True,
    )

    # -------------------------------- Tarefas --------------------------------
    task_research = Task(
        description=(
            "Analyze the following dossier and extract all structured market parameters. "
            "If the dossier contains an update, use the updated values.\n{dossier}"
        ),
        expected_output="A MarketBrief with exact demand, cost and regulatory values.",
        agent=researcher,
        output_pydantic=MarketBrief,
    )

    # ---------------- Guardrails (verificação determinística) ----------------
    def _guard(name, result, schema, check):
        brief = parse_model(task_research.output, MarketBrief)
        if brief is None:  # sem MarketBrief legível não há como verificar
            print(f"\n[GUARDRAIL] {name}: MarketBrief ilegível, verificação saltada\n")
            return True, result.raw
        model = parse_model(result, schema)
        if model is None:
            GUARDRAIL_REJECTIONS[name] += 1
            return False, "REJECTED: the answer must be valid JSON matching the requested schema."
        errors = check(model, brief)
        if errors:
            GUARDRAIL_REJECTIONS[name] += 1
            print(f"\n[GUARDRAIL] {name} rejeitado:\n  - " + "\n  - ".join(errors) + "\n")
            return False, FEEDBACK + "\n".join(f"- {e}" for e in errors)
        print(f"\n[GUARDRAIL] {name} aprovado: números conferem com as ferramentas\n")
        return True, result.raw  # texto -> o CrewAI volta a gerar o objeto Pydantic

    def quant_guardrail(result):
        return _guard("quant", result, QuantitativeStrategy, check_quant)

    def critic_guardrail(result):
        quant = parse_model(task_quant.output, QuantitativeStrategy)
        if quant is None:
            print("\n[GUARDRAIL] critic: QuantitativeStrategy ilegível, verificação saltada\n")
            return True, result.raw
        return _guard("critic", result, RiskAudit,
                      lambda audit, brief: check_audit(audit, brief, quant.expected_incumbent_q2))

    task_quant = Task(
        description=(
            "Using the MarketBrief, call cournot_equilibrium_solver to determine the "
            "unconstrained Nash equilibrium fleet sizes, price and VeloGrid profit. "
            "Then flag whether q1 + q2 exceeds the municipal fleet cap and whether q1 exceeds "
            "the discount threshold. Report only numbers returned by the tool."
        ),
        expected_output="A QuantitativeStrategy with exact solver outputs.",
        agent=quant_strategist,
        context=[task_research],
        output_pydantic=QuantitativeStrategy,
        guardrail=quant_guardrail,
    )

    task_critique = Task(
        description=(
            "Audit the QuantitativeStrategy against the municipal rules in the MarketBrief. "
            "Hold MetroMove's fleet at expected_incumbent_q2. You MUST call "
            "regulatory_and_retaliation_simulator once for each strategy you compare, at least: "
            "(1) the unconstrained Cournot fleet, and (2) a fleet exactly at the discount "
            "threshold. Then you MUST call best_regulated_fleet_finder to get the constrained "
            "optimum. Every number in your answer must be copied from a tool output; answers "
            "with self-computed numbers are automatically rejected. "
            "Set threshold_cliff_detected to true only if a fleet just above the discount "
            "threshold earns less than a fleet exactly at it. List competitive retaliation "
            "and regulatory risks."
        ),
        expected_output="A RiskAudit comparing unconstrained vs. regulation-aware strategies.",
        agent=risk_critic,
        context=[task_research, task_quant],
        output_pydantic=RiskAudit,
        guardrail=critic_guardrail,
    )


    task_memo = Task(
        description=(
            "Produce a final Board Entry Advisory Memo for VeloGrid's Board of Directors "
            "(max 400 words, Markdown). Include: a clear GO / CONDITIONAL GO / NO-GO decision, "
            "the target fleet size, expected monthly profit and price, why the target differs "
            "from the unconstrained Cournot answer (if it does), and the top 3 risks with "
            "mitigations. Use only numbers from the upstream outputs, with EUR as the currency. "
            "Date the memo {today}."
        ),
        expected_output="An executive Markdown memo ready for VeloGrid's Board of Directors.",
        agent=managing_partner,
        context=[task_research, task_quant, task_critique],
        human_input=human_review,
    )

    crew_kwargs = dict(
        agents=[researcher, quant_strategist, risk_critic, managing_partner],
        tasks=[task_research, task_quant, task_critique, task_memo],
        process=process,
        verbose=True,
    )
    if process == Process.hierarchical:
        crew_kwargs["manager_llm"] = get_crew_llm(temperature=0.1)
    return Crew(**crew_kwargs)


def _dump(task_output) -> dict | str:
    if getattr(task_output, "pydantic", None) is not None:
        return task_output.pydantic.model_dump()
    return getattr(task_output, "raw", str(task_output))


def _usage(result) -> dict:
    usage = getattr(result, "token_usage", None)
    if usage is None:
        return {}
    return usage.model_dump() if hasattr(usage, "model_dump") else dict(usage)


def main() -> None:
    process_name = os.getenv("CREW_PROCESS", "sequential").lower()
    scenario = os.getenv("AURA_SCENARIO", "base").lower()
    human_review = os.getenv("HUMAN_REVIEW", "0") == "1"
    if scenario not in SCENARIOS:
        raise SystemExit(f"AURA_SCENARIO tem de ser um de {list(SCENARIOS)}")
    process = Process.hierarchical if process_name == "hierarchical" else Process.sequential

    crew = build_aura_crew(process=process, human_review=human_review)
    start = time.perf_counter()
    result = crew.kickoff(inputs={"dossier": SCENARIOS[scenario],
                                  "today": f"{datetime.now():%d %B %Y}"})
    elapsed = time.perf_counter() - start

    # ---------------------- gravar resultados da execução ----------------------
    run_dir = Path("runs") / f"{datetime.now():%Y%m%d_%H%M%S}_{process.value}_{scenario}"
    run_dir.mkdir(parents=True, exist_ok=True)
    names = ["1_market_brief", "2_quant_strategy", "3_risk_audit", "4_board_memo"]
    outputs = {n: _dump(t) for n, t in zip(names, result.tasks_output)}
    (run_dir / "task_outputs.json").write_text(json.dumps(outputs, indent=2, ensure_ascii=False))
    (run_dir / "board_memo.md").write_text(result.raw)
    metrics = {
        "process": process.value,
        "scenario": scenario,
        "model": os.getenv("LLM_MODEL"),
        "wall_clock_seconds": round(elapsed, 1),
        "token_usage": _usage(result),
        "guardrail_rejections": GUARDRAIL_REJECTIONS,
    }
    (run_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))

    print("\n=== BOARD ENTRY MEMO ===\n")
    print(result.raw)
    print(f"\nResultados gravados em {run_dir}/  ({elapsed:.1f}s)")


if __name__ == "__main__":
    main()
