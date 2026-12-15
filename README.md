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
uv run pytest -v             # 48 tests, no API calls
```

## Run

```bash
uv run python run.py                                   # mock agent (no API, free) — checks the pipeline
uv run python run.py --velogrid cournot                # rational benchmark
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
uv run python experiments.py ablation --seeds 1 --repeats 2 --variants no_memory no_guardrail --backend openai  # repeat chosen variants
uv run python experiments.py consistency --runs 3 --board --backend openai   # the full orchestration pipeline
```

Trajectories go to `results/trajectories/`, named after the experiment and variant
(e.g. `..._ablation-no_memory-rep1_...`). Runs made before 14-12-2026 have no variant in the name and no
JSON reminder (DECISIONS.md D14).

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
| `tests/` | verification (pytest) |
| `DECISIONS.md` | decision log |
| `ai_usage_reflection.ipynb` | required AI usage & reflection log |
