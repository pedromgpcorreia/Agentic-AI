# Project Aura — Capstone (Agentic AI, FEP 2026/27)

Agentic LLM firms competing in a networked agent-based model of Porto's
shared micro-mobility market: VeloGrid (entrant) vs MetroMove (incumbent),
ten transit hubs, a commuter word-of-mouth network, a regulator and an
SDG equity guardrail.

**Report:** [`report/Project_Aura_Report.pdf`](report/Project_Aura_Report.pdf) (Springer LNCS template; the Word
source is in the same folder). Course: Agentic AI, FEP 2026/27, Project 2.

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
uv run pytest -v             # 57 tests, no API calls
```

## Run

```bash
uv run python run.py                                   # mock agent (no API, free) — checks the pipeline
uv run python run.py --velogrid cournot                # rational benchmark (ignores the 750 fare-cut rule)
uv run python run.py --velogrid cournot_capped         # same rule, but respects the 750 threshold [D21]
uv run python run.py --backend openai                  # real LLM agent
uv run python run.py --backend openai --metromove llm  # LLM vs LLM
uv run python run.py --topology small_world --no-word-of-mouth --no-memory
uv run python run.py --velogrid cournot_capped --guardrail-all-firms   # what-if: equity rule on both firms [D26]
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

### Equity rule on both firms with the LLM (`results/colab_d26/`, D27)

Six more Colab runs (gemma4:12b + board, `--guardrail-all-firms`, seeds 0–2, `colab/aura_colab_d26.ipynb`),
against the same seeds with the rule on VeloGrid only. Means of 3 seeds; `analysis.py` → `results/analysis_d26_*.csv`.

| | radial, VeloGrid only | radial, both firms | small-world, VeloGrid only | small-world, both firms |
|---|---|---|---|---|
| City-wide equity (weekly mean) | 0.464 | 0.604 | 0.493 | 0.603 |
| Weeks below 0.60 | 12 | 0 | 12 | 0 |
| VeloGrid profit (k) | 321.7 | 283.9 (−11.8%) | 305.8 | 287.3 (−6.0%) |
| MetroMove profit (k) | 238.8 | 223.0 (−6.6%) | 227.1 | 215.5 (−5.1%) |
| Consumer surplus | | −4.4% | | +0.2% |

MetroMove moves vehicles from the core to the periphery, where VeloGrid's profit falls by two thirds; the
rule-based counterfactual of D23 gives the same pattern (VeloGrid −9.9%, MetroMove −5.9%, consumers −2.7%).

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
The intermediate cities between radial and small-world (radial + 0 to 8 shortcuts, 10 seeds) are in
`sensitivity/cities.py` [D25].

```bash
uv run --with SALib python sensitivity/sweep.py  sensitivity/round1 all
uv run --with SALib python sensitivity/sweep2.py sensitivity/round2 reps inter robust sobol
uv run python sensitivity/cities.py
```

The mock backend is a scripted stand-in that follows the protocol (calls a tool,
returns JSON) but does not reason. Use it to test the code, never as a result.

## Running with a real LLM

Check one week first, to see that the model calls the tools and returns valid JSON:

```bash
uv run python run.py --backend openai --ticks 1
```
If `fallback_ticks` is 1, open the JSON and read `info.error`.

Switch the model's hidden "thinking" off with `LLM_REASONING_EFFORT=none` in `.env` (D20). All the
results in this repository were made that way. With thinking on, gemma4:12b took about 12 minutes per
week on a MacBook Air; with it off, 72 to 95 seconds. A board meeting takes a few minutes more, so a
12-week run with the board takes about 11 to 20 minutes on the Colab T4. The time of each decision is
saved in the trajectory (`info.trace.seconds`).

## How to rebuild the figures and tables

No LLM calls are needed: everything is read from the saved runs or computed with rule-based firms.

```bash
uv run python analysis.py                    # results/figures/*.png and results/analysis_*.csv
uv run python sensitivity/cities.py          # intermediate cities [D25]
uv run python sensitivity/fig.py  sensitivity/round1 sensitivity   # D23 figures, from the saved runs
uv run python sensitivity/fig2.py sensitivity/round2 sensitivity
```
The commands that re-run the D23 sweeps are in the section above (`SALib` needed).

## Known limitations

1. **Stylised city.** Ten hubs with synthetic demand and population; the model is checked against theory
   (Cournot equilibrium, the class model) and between runs, not calibrated to real data.
2. **Few LLM runs.** 3 seeds per experiment (Class 11 minimum); one local model (gemma4:12b), thinking off.
   Identical LLM runs differ by a CV of 4.1%, about five times the environment's noise; a 1% standard error
   would need about 17 runs per cell (D23). The Cournot rule capped at 750 beats every LLM run (24 of 24).
3. **Only VeloGrid is an LLM.** MetroMove follows the Cournot rule; LLM against LLM was not tested. The
   sensitivity analysis (D23, D25) uses rule-based firms only.
4. **Quantities only.** Firms choose fleets (Cournot), not prices, and commuters do not choose by price (O1).
5. **The weekly agent does not always check its own plan.** Over all runs up to 13-12, 41% of its plans were
   never evaluated with the tool and 31% of the totals in its text are wrong (AI log, entry 8). In the six
   consistency runs, 46% of the submitted plans had been evaluated without the board and 100% with it (D24).
6. **The board's Regulator copies numbers badly.** It wrote an equity ratio the tool never returned in 5 of
   27 meetings; the verifier caught all 5 and the deterministic board was used (entry 12).
7. **With the board, the weekly agent mostly copies the directive** (directive gap 0.002): more reliable,
   less autonomous.
8. **After the shock, the board's plan tool ignores the city cap.** `tool_evaluate_plan` does not apply the
   proportional cut of the 1,150 cap, so the profit it announces does not happen (the Regulator flags
   `city_cap_ok: false`, but no tool measures the loss).
9. **The shock has two parts at once** (MetroMove's cost falls from 45 to 22 and the city cap from 1,400 to
   1,150). D23 shows the cap alone raises MetroMove's profit by 26%, so part of its gain in the shock comes
   from the cap, but the two parts were not separated in the LLM runs.
10. **The equity guardrail applies to VeloGrid only.** City-wide equity stays at or below 0.50 even with a
    floor of 0.80 for VeloGrid. Binding both firms (`--guardrail-all-firms`, off by default) reaches 0.60, at a
    cost to both firms and to riders (D23, D26). Six LLM runs with the switch on confirm it: city-wide equity
    0.60 in every week, VeloGrid −12% and MetroMove −7% on the radial city (D27). All other LLM runs use the
    default: VeloGrid only.
11. **The plain Cournot rule pays the 15% fare cut** from its fourth week; comparisons built on it can
    reflect the week it starts paying, not the experiment (D21, D25, AI log entries 10 and 15).
12. The tool description of `evaluate_plan` in the base prompt still says "social discount", even in prompt v2.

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
| `sensitivity/` | sensitivity analysis with rule-based firms: scripts, results, figures, README [D23]; intermediate cities (`cities.py`) [D25] |
| `colab/` | notebooks that ran the final experiments on a Colab GPU (D27: `aura_colab_d26.ipynb`) |
| `ai_usage_reflection.ipynb` | AI usage and reflection log (brief 4.2) |
| `tests/` | verification (pytest) |
| `DECISIONS.md` | decision log |
