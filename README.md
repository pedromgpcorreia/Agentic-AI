# Project Aura — Capstone (Agentic AI, FEP 2026/27)

Agentic LLM firms competing in a networked agent-based model of Porto's
shared micro-mobility market: VeloGrid (entrant) vs MetroMove (incumbent),
ten transit hubs, a commuter word-of-mouth network, a regulator and an
SDG equity guardrail.

```
layer 1  transit graph (NetworkX)   10 hubs, radial or small-world
layer 2  commuters (Mesa agents)    ride, meet stockouts, tell friends, switch firm
market   Cournot per hub            deterministic, never computed by the LLM
firms    LLM agent or Cournot rule  Observe → Recall → Plan → Act → Reflect → Update
govern.  regulator + safeguards     city cap, HHI, predation, equity guardrail, kill switch
board    4-agent CrewAI crew        analyst, quant, regulator, managing partner; meets every 4 weeks
```

## Setup

```bash
uv sync                      # installs from pyproject.toml (Python ≥ 3.12)
cp .env.example .env         # then fill in ONE backend (never commit .env)
uv run pytest -v             # 52 tests, no API calls
```

## Run

```bash
uv run python run.py                                   # mock agent (no API, free) — checks the pipeline
uv run python run.py --velogrid cournot                # rational benchmark (ignores the 750 fare-cut rule)
uv run python run.py --velogrid cournot_capped         # same rule, but respects the 750 threshold [D21]
uv run python run.py --backend openai                  # real LLM agent
uv run python run.py --backend openai --metromove llm  # LLM vs LLM
uv run python run.py --topology small_world --no-word-of-mouth --no-memory
```
Each run prints a summary and saves the full trajectory (every decision,
rationale, reflection, tool call, safeguard note and regulator flag) to
`results/<label>.json`.

## Strategy board (merge with the class exercise)

The four agents of the class exercise (`class_exercise/`) meet before weeks 1, 5 and 9, read the
simulation through deterministic tools, and the Managing Partner writes a `BoardBrief` with the SDG
audit. Its directive goes into the weekly agent's observation (DECISIONS.md D15–D20).

```bash
uv run python run.py --board                                      # deterministic board + mock agent (instant)
uv run python run.py --board --backend openai --ticks 4           # first real test: 2 meetings, 4 weeks
caffeinate -i uv run python run.py --board --backend openai       # full run
caffeinate -i uv run python run.py --board --shock-week 7 --backend openai   # with the cost shock [D19]
uv run python run.py --board --board-process hierarchical --backend openai  # class topology switch [D18]
uv run python run.py --board --sdgs 11 16                         # SDGs reported in the brief [D17]
```
Add `--board-verbose` to watch the CrewAI agents. Each meeting is saved in the trajectory under
`board` (the four contracts, time, tokens, verifier rejections, engine).

## Validation experiments

```bash
uv run python experiments.py consistency --runs 3 --backend openai   # flip rate, CV, schema compliance
uv run python experiments.py topology --seeds 10 --velogrid cournot  # radial vs small-world
uv run python experiments.py ablation --seeds 1 --backend openai     # every variant once: memory / word of mouth / guardrail off, prompt v1
uv run python experiments.py topology --seeds 10 --velogrid cournot --graph-seed 7  # one fixed small-world graph [D4]
uv run python analysis.py                                            # figures (results/figures) + benchmark and SNA tables, no API
uv run python experiments.py ablation --seeds 1 --repeats 2 --variants no_memory no_guardrail --backend openai  # repeat chosen variants
uv run python experiments.py consistency --runs 3 --board --backend openai   # the full orchestration pipeline
```

Trajectories go to `results/trajectories/`, named after the experiment and variant
(e.g. `..._ablation-no_memory-rep1_...`). Runs made before 14-12-2026 have no variant in the name and no
JSON reminder (DECISIONS.md D14).

### Results of the final runs (gemma4:12b, Colab T4, `results/colab/`)

24 runs of 12 weeks, 3 seeds each, thinking off, made with `colab/aura_colab_experiments.ipynb`
(clones commit 3407c50 and applies the D4/D21 patch now in this branch). `analysis.py` turns them into
`results/analysis_colab_*.csv` and `results/figures/colab_experiments.png`. VeloGrid profit over 12 weeks
(thousand EUR); both Cournot columns are computed week by week against the same rival fleet (D21).

| Experiment | LLM mean (sd) | Cournot plain | Cournot capped at 750 | LLM vs capped | Weeks > 750 |
|---|---|---|---|---|---|
| radial + board | 321.7 (3.8) | 286.5 | 346.5 | −7.1% | 0.3 |
| small-world + board | 305.8 (11.9) | 283.3 | 331.1 | −7.7% | 0 |
| shock week 7 + board | 292.9 (22.7) | 293.2 | 332.5 | −12.0% | 0 |
| full, no board | 308.0 (25.6) | 274.2 | 348.2 | −11.5% | 1.7 |
| no memory | 314.3 (6.2) | 276.1 | 347.2 | −9.5% | 0.7 |
| no guardrail | 321.0 (7.2) | 275.2 | 345.9 | −7.2% | 0.3 |
| no word of mouth | 309.1 (27.4) | 273.4 | 350.2 | −11.7% | 1.3 |
| prompt v1 | 245.7 (3.1) | 277.6 | 362.3 | −32.2% | 8.7 |

No run beats the capped rule (24/24); prompt v2 beats the plain rule in 19 of 21 runs. The board fell back to
the deterministic board in 5 of 27 meetings, every time because the Regulator wrote an equity ratio that the
audit tool did not return (AI log, entry 12).

### Tool-call accuracy in the consistency runs (`results/analysis_tool_calls.csv`)

Three identical runs per setting (radial, seed 42, prompt v2), checked with the audit of AI log entry 8 [D24]:

| | without board | with board |
|---|---|---|
| decisions by the LLM (fallback weeks) | 35 (1) | 36 (0) |
| called at least one tool | 100% | 100% |
| tool calls per decision | 3.5 | 2.3 |
| submitted a plan it had evaluated with the tool | 46% | 100% |
| stated this week's total in the rationale / and it was wrong | 31% / 9% | 19% / 14% |
| JSON needed a repair | 40% | 3% |
| weeks with the final fleet above 750 | 11% | 0% |

Decision flip rate 0.467 → 0.008, CV of profit 4.1% → 0.08%, schema valid at the first try 58% → 97%
(`results/consistency_openai_radial_*.json`).

### Sensitivity analysis (`sensitivity/`)

About 8,000 runs with rule-based firms (VeloGrid: Cournot capped at 750; MetroMove: Cournot), so that every
difference comes from the model, not from the LLM [D23]: one-at-a-time sweeps with 10 seeds, Morris screening,
Sobol indices, a replication check over 50 seeds, two-way grids, a policy counterfactual and robustness checks
(small-world, 24 weeks, rival cost, demand slope). Methods, results and references in `sensitivity/README.md`.

```bash
uv run --with SALib python sensitivity/sweep.py  sensitivity/round1 all
uv run --with SALib python sensitivity/sweep2.py sensitivity/round2 reps inter robust sobol
```

The mock backend is a scripted stand-in that follows the protocol (calls a tool,
returns JSON) but does not reason. Use it to test the code, never as a result.

## First thing to do with a real LLM

Run one tick and read the trajectory, to check that the model calls the tools
and returns valid JSON:

```bash
uv run python run.py --backend openai --ticks 1
```
If `fallback_ticks` is 1, open the JSON and read `info.error`.

Local models with "thinking" are slow (gemma4:12b on a MacBook Air: ~12 min per
week). Add `LLM_REASONING_EFFORT=none` to `.env` to switch thinking off; the time of
each decision is saved in the trajectory (`info.trace.seconds`).

## Layout

| Path | Content |
|---|---|
| `aura/config.py` | every parameter and switch, tagged with its decision in `DECISIONS.md` |
| `aura/network.py` | hubs, topologies, betweenness, graph metrics |
| `aura/market.py` | Cournot, profits, HHI, equity ratio, what-if tool |
| `aura/governance.py` | regulator criteria, safeguards, SDG guardrail, kill switch |
| `aura/model.py` | Mesa model and commuter agents |
| `aura/controllers.py` | Cournot rule and the LLM agent (memory, prompt, tools) |
| `aura/llm.py` | OpenAI-compatible and mock backends, tool-calling loop |
| `aura/schemas.py` | Pydantic contract of an agent decision |
| `aura/board.py` | strategy board: contracts, tools, verifiers, CrewAI crew, deterministic board |
| `class_exercise/` | the class exercise this project extends (Project Aura, CrewAI), with its runs |
| `run.py`, `experiments.py` | one run; validation experiments |
| `analysis.py` | figures and tables for the report from the saved runs (no LLM calls) |
| `sensitivity/` | sensitivity analysis with rule-based firms: scripts, results, figures, README [D23] |
| `colab/` | notebook that ran the final experiments on a Colab GPU |
| `ai_usage_reflection.ipynb` | AI usage and reflection log (brief 4.2) |
| `tests/` | verification (pytest) |
| `DECISIONS.md` | decision log |
| `ai_usage_reflection.ipynb` | required AI usage & reflection log |
