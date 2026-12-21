# Decision log

The professor's advice: *don't get stuck — document the decision and move on.*
Each entry says what we decided, what else we could have done, why, and how to
revisit it. Parameter values live in `aura/config.py`, tagged with these numbers.

Status: **D** = decided, **R** = decided but to revisit with data, **O** = open.

| # | Topic | Decision | Status |
|---|---|---|---|
| D1 | Second network layer | Commuter word-of-mouth (social contagion) | D |
| D2 | Who is an LLM agent | VeloGrid = LLM; MetroMove = Cournot rule (switch allows LLM vs LLM) | D |
| D3 | Time | 12 weekly ticks; VeloGrid enters at 50% of its Nash fleet, MetroMove starts at monopoly | R |
| D4 | Topologies | Radial (hub-and-spoke) vs small-world, same 10 hubs | D |
| D5 | Hubs | 10 stylised Porto hubs in 3 districts | R |
| D6 | Market | Cournot per hub, class parameters scaled to hubs | D |
| D7 | Commuters | Riders sized to the Nash market; Granovetter threshold contagion | R |
| D8 | Agentic loop | Own Python loop, one LLM call per tick, memory of episodes + lessons | D |
| D9 | LLM backend | Any OpenAI-compatible endpoint; mock backend for tests | D |
| D10 | Regulator criteria | City cap, social discount, HHI dominance, predatory pricing, equity | D |
| D11 | SDG metric & guardrail | Peripheral Access Equity Ratio, minimum 0.60, deterministic reallocation | R |
| D12 | Safeguards / escape capsule | Clip + per-tick fallback + kill switch | D |
| D13 | Prompt v2 | Clarified labels after the first real run; v1 kept as an ablation | D |
| D14 | JSON reminder | Remind the answer format after tool results; switch to compare | D |
| D15 | Strategy board (merge with the class exercise) | The class 4-agent CrewAI crew meets on top of the simulation before weeks 1, 5, 9 | D |
| D16 | How the board acts | Its brief becomes a directive in the weekly agent's observation; the equity guardrail stays as a safety net | D |
| D17 | SDG rule of the Managing Partner | The Partner checks the equity of the **Quant's plan** and must change it if < 0.60; which SDGs the brief reports is a switch | R |
| D18 | Board topology | Sequential by default; hierarchical kept as a switch (class results already compare them) | D |
| D19 | Cost shock | Class "shock" scenario mid-run (week 7): MetroMove cost 45 → 22, city cap 1,400 → 1,150 | D |
| D20 | Verifiers, one model, no thinking | Class numeric guardrails ("verifiers") on every board task; same model and .env as the weekly agent; thinking off | D |
| D21 | Second rational benchmark | Cournot rule that also respects the 750 fare-cut threshold (`cournot_capped`), next to the plain one | D |
| D22 | Final experiment set | gemma4:12b, thinking off, 3 seeds per cell, run on a Colab T4; results in `results/colab/` | D |
| D23 | Sensitivity analysis of the model | Rule-based firms, ≈ 8,000 runs: OAT, Morris, Sobol, 50-seed replications, grids, policy what-if, robustness; `sensitivity/` | D |
| D24 | Tool-call accuracy | Audit of entry 8 applied to the 6 consistency runs; `results/analysis_tool_calls*.csv` | D |
| D25 | Intermediate cities | Radial + 0 to 8 shortcuts (8 = small-world density), rule-based firms, 10 seeds; `sensitivity/cities.py`, `aura/` unchanged | D |
| D26 | Equity rule on both firms (what-if) | `guardrail_all_firms` switch, off by default; reproduces the D23 policy counterfactual | D |
| D27 | Equity rule on both firms with the LLM | 6 Colab runs (gemma4:12b + board, D26 on, 2 topologies × 3 seeds); `results/colab_d26/`, `analysis.py` → `d26()` | D |
| O1 | Price as a decision | Fleet only for now; bounded price adjustment (±20%) is level 3 | O |
| O2 | Charging network | Not modelled; level 4 if time allows | O |
| O3 | LLM "board" (Regulator + Managing Partner with CrewAI) | Done: see D15–D20 | D |
| O4 | Which LLM | To choose after the tool-calling test (see README) | O |

---

### D1 — Second network layer: word of mouth
- **Decision.** Commuters form a friendship network. A commuter who meets a stockout may switch firm; a commuter whose friends report bad experiences with his firm switches if their share exceeds his personal threshold.
- **Alternatives.** Charging/rebalancing network with node capacities.
- **Why.** Gives a real social network to analyse (SNA criterion), reuses Project 1 (social influence) and the Closure lecture on contagion (Granovetter, Centola).
- **Revisit.** O2 adds charging as an optional layer.

### D2 — LLM agents
- **Decision.** VeloGrid is run by the LLM agent; MetroMove follows the Cournot best response. `--metromove llm` gives LLM vs LLM.
- **Why.** The Track-3 capstone must benchmark LLM agents against rational rules; one LLM firm makes results interpretable and halves cost.

### D3 — Time and initial state
- **Decision.** 12 ticks (brief: T ≥ 10), one tick = one week. Story = market entry: MetroMove starts at its monopoly fleet, VeloGrid at 50% of its Nash fleet.
- **Consequence.** Under Cournot vs Cournot the fleets converge to Nash in ~8 ticks, so the benchmark is dynamic, not static.
- **Revisit.** Entry share is arbitrary; test 0.25 and 0.75 in the sensitivity analysis. → Done (D23): 0.25 costs 7% of profit, 0.75 gains 2%.

### D4 — Topologies
- **Decision.** Same 10 hubs, two edge structures: radial (all linked to Trindade + 3 outer links) and Watts–Strogatz (k=4, p=0.3).
- **Correction (15-12-2026).** This entry said "seed fixed", but the code always used the run seed: every small-world run
  has its own graph (the radial graph never changes). That is why the Cournot topology sweep has std 0 for consumer
  surplus in radial and 1,548 in small-world. Kept as the default (results are about small-world graphs in general, and
  all earlier runs stay reproducible); `Config.graph_seed` / `--graph-seed N` fixes one graph for every run when the
  comparison must hold the graph constant. Report which one was used.
- **Why.** The class networks guide recommends radial vs small-world; same nodes isolate the effect of structure.
- **How topology matters.** (i) demand intercept gets a centrality premium, `a_v = base_a_v (1 + 0.2 · betweenness_v)`; (ii) 25% of friendships link adjacent hubs.

### D5 — Hubs
- **Decision.** Trindade, Aliados, Boavista (core); Asprela, Matosinhos, Gaia (middle); Campanhã, Paranhos, Ramalde, Rio Tinto (periphery). Demand intercepts 115–165 (mean 138.5 ≈ class a = 140). Populations are stylised (thousands), periphery larger and with lower willingness to pay.
- **Revisit.** Replace stylised populations with INE census figures if time allows (calibration step).

### D6 — Market
- **Decision.** Each hub is a Cournot duopoly, `P_v = a_v − b (q1_v + q2_v)`, b = 0.5 per hub, c1 = 35, c2 = 45. Ten identical hubs with b = 0.5 reproduce exactly the class market (a = 140, b = 0.05, q1* = 766.67) — unit-tested.
- Profit includes utilisation: `(P_v · (1 − discount) · u_iv − c_i) q_iv`. With u = 1 it is the class model.

### D7 — Commuters
- **Decision.** Commuters per hub = Nash fleet × trips per vehicle / ride probability (0.75 / 0.8), so supply meets demand at Nash on average. Each rides with p = 0.8; a stockout pushes them to the rival's spare vehicles. Thresholds θ ~ U(0.2, 0.6); switch probabilities 0.3 (own stockout) and 0.3 (social).
- **Revisit.** Switch probabilities and thresholds are assumed, not measured → one-at-a-time sweep with ≥ 10 seeds. → Done (D23): they move profits by < 0.5%; own stockouts drive switching, word of mouth adds little.

### D8 — Agentic loop
- **Decision.** Observe (code) → Recall (code, last 3 episodes + last 5 lessons) → Plan + Reflect (one LLM call, with tools `best_response_plan` and `evaluate_plan`) → Act (code, after safeguards) → Update (lesson + episode to memory).
- **Why.** One call per tick keeps cost manageable for N ≥ 3 runs × 2 topologies; our own loop is easy to explain in the oral. Memory is a compact summary (Closure lecture: "lost in the middle").
- **Ablation.** `--no-memory`.

### D9 — LLM backend
- **Decision.** OpenAI-compatible client configured in `.env`; temperature 0.2 (Closure lecture: τ ≤ 0.2). A deterministic mock backend runs the whole pipeline without network — never report mock results as LLM results.

### D10 — Regulator criteria
| Criterion | Rule | Action |
|---|---|---|
| City fleet cap | both firms ≤ 1,400 vehicles (Ordinance 2026-14) | fleets scaled down proportionally |
| Social discount | firm fleet > 750 → 15% fare discount | applied to that firm's revenue |
| Dominance | hub HHI (fleet shares) > 7,500 (≈ one firm > 85%) | flag |
| Predatory pricing | at the 3 most central hubs, a firm with > 50% share and price below its marginal cost | flag |
| Equity | market Peripheral Access Equity Ratio < 0.60 | flag |
- **Revisit.** HHI 7,500 is our choice (duopoly HHI is always ≥ 5,000).

### D11 — SDG metric and guardrail
- **SDGs.** SDG 10 (Reduced Inequalities) and SDG 11 (Sustainable Cities and Communities).
- **Metric.** Peripheral Access Equity Ratio = (vehicles per 1,000 residents in periphery hubs) / (same in core hubs).
- **Guardrail.** If VeloGrid's ratio < 0.60 (threshold from the HITL lecture example), the Managing-Partner rule moves vehicles from core to periphery, keeping the total, until the ratio is exactly 0.60 (closed-form, unit-tested).
- **Finding so far.** The guardrail costs VeloGrid ≈ 2% of profit (mock and Cournot runs); MetroMove gains. Market-wide equity stays ≈ 0.46 because MetroMove has no guardrail.

### D12 — Safeguards: the escape capsule
Three levels, all deterministic:
1. **Clip** every plan: missing/invalid hubs keep last week's fleet, negatives → 0, each hub moves at most ±40% (or 10 vehicles) per week, firm total ≤ 1,000.
2. **Per-tick fallback**: if the LLM fails (API error, timeout, invalid JSON after one repair), the firm uses the Cournot best response that week. Logged.
3. **Kill switch**: if the LLM plan earns < 60% of the best-response benchmark for 3 weeks in a row (both at full utilisation), the firm is handed to the Cournot rule for the rest of the run. Logged with the tick.

### D13 — Prompt v2 (after the first real LLM run)
- **Evidence.** First full run with gemma4:12b (local Ollama, thinking off, prompt v1, 13-12-2026):
  12/12 valid decisions, no fallback, no clipping, cumulative profit 261k (Cournot run: 253k). But the
  agent (i) crossed 750 vehicles in week 6 (profit −31%) and kept growing to 841, writing that the
  mandatory 15% social discount must be "secured" as a benefit; (ii) blamed itself for the market-wide
  equity flag (driven by MetroMove) and invented a 0.50 threshold.
- **Cause (ours).** The observation called the penalty `social_discount_threshold` without saying it cuts
  revenue; the regulator flag did not say it covers both firms.
- **Decision.** Prompt v2 (default): explicit PENALTY rule, renamed fields (`fare_cut_penalty_15pct_...`,
  `my_equity_ratio`), market-wide flags labelled as such. v1 kept (`--prompt v1`) → prompt-phrasing
  ablation, as suggested in the Class 11 validation guide.
- **Also decided.** `LLM_REASONING_EFFORT=none` for local runs: 72 s/week instead of 12 min/week.

### D14 — JSON reminder after tool results (14-12-2026)
- **Evidence.** In the 13-12 runs only 47% of decisions were valid at the first try (100% after one repair).
  The trajectories now store the reason of every repair: all but one were "no JSON object found" — after
  using the tools the model answered in prose.
- **Decision.** After the tool results, the loop adds one short user message: when you are done, reply with
  ONLY the JSON object. Default on; `--no-json-reminder` turns it off.
- **Consequence for comparisons.** Runs before 14-12 were made without the reminder. Compare like with like:
  the reminder can change behaviour, not only format (it may make the agent stop calling tools sooner).
- **Also changed.** Experiment trajectories are now named after the experiment and variant
  (`..._ablation-no_memory-rep1_...`) and each ablation call writes its own CSV. Before, the file name did not
  say which variant it was, and the variants were misread once (see AI log, entry 6).

### D15 — Strategy board: the class crew on top of the live city (15-12-2026)
- **What.** The four agents of the class exercise (Project Aura, `class_exercise/`) become VeloGrid's strategy
  board (`aura/board.py`). The weekly LLM agent stays the firm "on the ground"; the board is the strategy and
  governance layer. Roles: Market Analyst (class Researcher; reads the simulation instead of a dossier), Quant
  Strategist, Municipal Regulator (class Adversarial Critic, as the project brief suggests in 2.2.2), Managing
  Partner (writes the brief with the SDG audit).
- **When.** Before weeks 1, 5 and 9 (`board_every = 4`): 3 meetings per run. The first meeting is the class
  entry decision; the other two react to what happened in the city.
- **Alternatives.** Only at the end (cheap, but the board would only comment and could not show the Partner
  changing the recommendation, as the brief asks); every 4 weeks plus extra meetings after shocks (more
  realistic, but a variable number of meetings makes runs harder to compare).
- **Switch.** `Config.board` / `--board`, off by default: every earlier run stays reproducible (checked: with
  the board off, the trajectories of the mock, Cournot, small-world and prompt-v1 runs are identical to before).

### D16 — How the board acts on the simulation
- **Decision.** The Managing Partner's brief becomes `board_directive` in the weekly agent's observation until the
  next meeting, and the weekly prompt gets one extra rule (follow it unless the data justify deviating, and say
  why). Both only when the board is on. The deterministic equity guardrail (D11) stays active every week.
- **New metric.** `directive_gap`: distance between the weekly agent's own proposal and the directive
  (sum of absolute differences / directive total; 0 = followed exactly). Shows whether the two layers agree.
- **Alternatives.** Partner replaces the guardrail (more "agentic", but no safety net if the LLM fails and we lose
  the comparison with earlier runs); directive applied directly (the weekly agent would stop deciding in meeting
  weeks and the two layers would blur).

### D17 — The SDG rule: what the Managing Partner compares with 0.60
- **Decision.** The equity ratio of the **Quant's proposed plan** (from the Regulator's `audit_plan` tool). If it
  is below 0.60 the Partner must change the recommendation (tool `rebalance_for_equity`, or its own plan checked
  with `audit_plan`); a verifier rejects any brief whose final plan is below the minimum.
- **Why.** The project brief (2.3.3) asks to show "how your Managing Partner agent modifies VeloGrid's recommended
  deployment strategy when that SDG indicator breaches a minimum threshold". The profit-maximising plan
  concentrates vehicles in the centre (equity ≈ 0.46–0.49), so the change happens for real.
- **Rejected.** Market-wide equity (always < 0.60 because of MetroMove, which VeloGrid does not control — the
  mistake of prompt v1); last week's VeloGrid equity (already ≥ 0.60 thanks to the guardrail, so it never fires).
- **Roles, as in the orchestration slides (separation of generation and verification).** The Quant proposes, the
  Regulator audits, the Partner decides; Python computes every number.
- **Threshold.** 0.60 comes from the course (Closure, *Human-in-the-loop MAS*, slide 8: `equity_threshold = 0.60`);
  the metric is the project brief's own example ("Peripheral Access Equity Ratio"). It is a value judgement.
- **To revisit (group).** Which SDGs: today 10 + 11 (`board_sdgs`, `--sdgs`). Option under discussion: 11 + 16,
  with `intervention_rate_velogrid` (share of weeks in which a fixed rule had to correct the AI) as the SDG 16
  metric; it is computed for every run, including earlier ones.

### D18 — Sequential vs hierarchical board
- **Decision.** Sequential by default; `--board-process hierarchical` kept. The class runs already compare them
  (hierarchical: role collapse, +24% time, same decision), so we do not repeat that comparison unless time allows.
- **Not tested end to end.** The hierarchical crew is built in the tests but only the real LLM runs it.

### D19 — Cost shock in the middle of a run
- **What.** `--shock-week 7`: from week 7, MetroMove's cost falls from 45 to 22 (green-fleet subsidy) and the city
  cap from 1,400 to 1,150 — the class "shock" scenario. The weekly agent sees the new cap at once; the board
  reacts at its week-9 meeting.
- **Hypothesis 6 of the class exercise.** In the class, the cap was applied keeping MetroMove's fleet fixed
  ("first come keeps the licence"), which gave VeloGrid 276.67 vehicles. Here the city cap cuts **both** firms
  proportionally (`governance.enforce_city_cap`). Comparing the two tests the class's own hypothesis that a
  different allocation of licences "would change everything". Report this explicitly.
- **Mock check.** With the deterministic board and the mock agent, MetroMove's profit rises from 220k to 350k
  after the shock; VeloGrid ends with 507 vehicles. Real-LLM results to come.

### D20 — Verifiers, one model, no hidden thinking
- **Verifiers.** The class "guardrails" (Python recomputes the agents' numbers and rejects answers that do not
  match) on all four board tasks, plus the SDG rule above. Called *verifiers* here so they are not confused with
  the SDG equity guardrail (D11). Up to 2 rejections per task; then the meeting is decided by the deterministic
  board and the error is logged (escape capsule, as in D12).
- **One model.** The board uses the same `.env` as the weekly agent (`BOARD_LLM_MODEL` may override it), so Ollama
  does not hold two models in memory.
- **Thinking off.** Test on 15-12-2026: `gemma4-12b-8k` without `reasoning_effort` answered "17 × 23" with 411
  tokens of hidden reasoning; with `reasoning_effort: "none"`, 102 visible tokens and no reasoning. The class runs
  (11–15 min each) had thinking on without knowing it. CrewAI 1.15.52 sends `reasoning_effort` to compatible
  servers, so `LLM_REASONING_EFFORT=none` works for the board too.
- **CrewAI settings.** Version pinned (1.15.52): the verifier hook reads the JSON from `.raw` because in this version
  it runs before `.pydantic` is filled (class lesson). Telemetry and the end-of-run "View trace?" question are off.
- **Engines.** `DeterministicBoard` (pure Python: mock backend, tests, fallback) and `CrewBoard` (CrewAI). Both
  produce the same `BoardBrief`, so the tests check the contracts and verifiers without an LLM; the CrewAI wiring
  is tested with a scripted fake LLM (`tests/test_board_crew.py`).

### D21 — A second rational benchmark that knows the 750 rule (15-12-2026)
- **Evidence.** The plain Cournot rule (`best_response_plan`) maximises profit hub by hub and ignores the firm-wide
  15% fare cut above 750 vehicles. Its fleet converges to ≈ 777, so from week 4 it pays the penalty every week. The same
  split scaled down to 750 earns ≈ 39% more per week (radial, seed 0: 31.0k vs 22.3k at week 12).
- **Consequence.** "The LLM beats Cournot" (≈ 300k vs 255k over 12 weeks) is mostly the plain rule paying an avoidable
  penalty. Over 12 weeks, radial seed 0, Cournot vs Cournot: plain 254.6k, capped **327.4k**, above every LLM run so far.
- **Decision.** Keep the plain rule (it is the textbook benchmark and the kill switch's reference, so earlier runs do not
  change) and add `cournot_capped`: the best response, or the same split scaled to the threshold, whichever earns more.
  It is a controller (`--velogrid cournot_capped`, ablation variant `cournot_capped_benchmark`) and a per-week number in
  every trajectory (`benchmark_capped_profit`, summary `cumulative_benchmark_capped_profit`). It is kept out of the LLM's
  observation and memory, so LLM runs are unchanged.
- **Not changed.** The kill switch still compares with the plain benchmark (D12). With the capped one it would fire more
  easily; to revisit if the group wants a stricter escape capsule.
- **Report.** Compare the LLM with both benchmarks: the plain one says whether the agent learned to avoid the penalty,
  the capped one says whether it beats a simple rule that already knows it.

### D22 — Final experiment set on a rented GPU (15-12-2026)
- **Why.** The ablations were N = 1 and the topology comparison with the LLM was missing. On a laptop CPU a board run
  takes hours; on a Colab T4 it takes 11 to 20 minutes, inside the Colab plan the group already had.
- **Decision.** Same model and settings as before (`gemma4:12b` via Ollama, thinking off, context 8192), seeds 0, 1, 2:
  topology radial and small-world with the board (6 runs), the week-7 shock with the board (3), and the five ablation
  variants without the board (15). Each run is a resumable unit copied to Google Drive as soon as it ends.
- **Graph seed.** Default (one small-world graph per run seed, D4); report it as "small-world graphs", not one graph.
- **Results.** README, "Results of the final runs"; AI log entries 12 and 13. Three seeds give a direction, not a test:
  report means with the spread and the individual runs.

### D23 — Sensitivity analysis of the model with rule-based firms (20-12-2026)
- **Why.** Class 11 asks for sensitivity analysis (OAT with ≥ 10 seeds, or global LHS / Sobol); D3 and D7 left two
  sweeps open; slide 11 of the presentation listed the equity minimum (0.50–0.80) and the fare-cut threshold (700–800).
- **Decision.** Run it on the model, not on the LLM: VeloGrid follows the Cournot rule capped at 750, MetroMove plain
  Cournot, so a 12-week run takes ≈ 0.2 s and ≈ 8,000 runs are affordable. LLM runs (≈ 15 min each with the board) would
  allow a handful of points at most. Design from the literature: extended OAT first (ten Broeke et al. 2016), Morris
  screening, then Sobol indices (Saltelli et al. 2010) because OAT alone misses interactions (Saltelli et al. 2019);
  replications checked over 50 seeds (Lee et al. 2015). Topology ("intermediate cities") is swept separately.
- **Results.** `sensitivity/README.md`. In short: the 750 trap exists only because 750 is below the plain Cournot fleet
  (≈ 777); the equity rule costs VeloGrid ≈ 1.4% of profit per +0.05 of θ and, on VeloGrid alone, never brings the city
  to 0.60; centrality is the strongest single driver; the LLM's run-to-run noise (CV 4.1%) is ≈ 5× the environment's.
- **Not in the model at first.** The "rule binds both firms" counterfactual used a two-line local switch; it was
  added to the model afterwards, off by default (D26).

### D24 — Tool-call accuracy in the consistency runs (20-12-2026)
- **Why.** Brief 2.2.3 asks the multi-run consistency test to quantify decision stability, tool-call accuracy and
  Pydantic schema compliance. The consistency summaries had the first and the last only.
- **Decision.** `analysis.py` → `tool_calls()` applies the checks of the AI log's audit (entry 8) to the six consistency
  trajectories: tools used, submitted plan = an evaluated plan, stated totals, repairs. Output:
  `results/analysis_tool_calls.csv` (summary) and `results/analysis_tool_calls_runs.csv` (one row per decision).
- **Result.** With the board, 36 of 36 submitted plans had been evaluated with the tool and no week crossed 750;
  without it, 16 of 35 (46%) and 11% of weeks above 750.

### D25 — Intermediate cities (20-12-2026)
- **Why.** At the presentation the professors asked whether other kinds of city had been tested; slide 11 listed
  intermediate topologies as a next step. D23 keeps the radial city and leaves the topology sweep to this entry.
- **Decision.** `sensitivity/cities.py` (results in `sensitivity/cities/cities.csv`, figure
  `sensitivity/sensitivity_cities.png`, test in `tests/test_sensitivity_cities.py`). Start from the radial city and add
  k = 0..8 shortcuts between outer hubs, drawn at random per seed and nested (k+1 keeps the first k). With 8 shortcuts
  the city has 20 links, the density of the small-world city, which is run as a reference. Nothing in `aura/` changes:
  the cities are built in the script from the radial graph, with the same travel times, betweenness and demand premium
  as `aura/network.py`, and handed to the model for one run. MetroMove follows the plain Cournot rule; VeloGrid the
  capped rule (as in D23) and, for comparison with the topology sweep of `experiments.py`, the plain rule. 10 seeds per city.
- **The plain rule hides the effect of the city.** With it, a city whose fleet grows one week more slowly also starts
  paying the 15% fare cut one week later (8 weeks instead of 9 in the small-world city, about 8k EUR). That is why
  VeloGrid's profit looked unchanged (+1%) in the small-world city in the Cournot topology sweep (slide 8); with the
  capped rule it is −1.9% (AI log, entry 15). The figure uses the capped rule; both rules are in the CSV.
- **Results (capped rule, mean of 10 seeds).** The busiest hub's betweenness falls smoothly from 0.92 (radial) to 0.41
  with 8 shortcuts; the small-world city has the same 20 links but 0.21, so where the links are matters, not only how
  many. Against the radial city, MetroMove loses 3.1% (4 shortcuts), 5.3% (8) and 6.9% (small-world); consumer surplus
  1.2%, 2.3% and 2.7%; VeloGrid 0.8%, 1.1% and 1.9%; city-wide equity rises from 0.46 to 0.48 and 0.49. The change is
  gradual, with no tipping point. It works through the demand premium of central hubs [D4], which D23 finds to be the
  strongest single driver of profits.
- **Not tested.** The intermediate cities with the LLM (cost).

### D26 — Switch: the equity guardrail binds both firms (20-12-2026)
- **Why.** D23's policy counterfactual (the equity rule on both firms) was run on a local copy of the code with a
  two-line change, so nobody could re-run it from the repository.
- **Decision.** The same two lines, now in the model: `guardrail_all_firms: bool = False` in `Config`, the guardrail
  condition in `AuraModel.step` becomes `(firm == "VeloGrid" or cfg.guardrail_all_firms) and cfg.sdg_guardrail`, and
  `run.py --guardrail-all-firms`. Off by default, so every earlier result is unchanged (checked: the Cournot topology
  sweep gives the same profits); `--no-guardrail` still switches the guardrail off for both firms.
- **Check.** `sensitivity/sweep2.py ... policy` re-run with the switch reproduces `sensitivity/round2/policy.csv`
  exactly (210 runs). With both firms bound, city-wide equity reaches the floor (0.60 at θ = 0.60); with VeloGrid only,
  0.46. Tests: `tests/test_guardrail_all_firms.py`. As in the rest of the model, fleets are rounded to one decimal, so a
  0.60 floor can land at 0.59997.
- **Scope.** A what-if for the SDG discussion. Off by default; the only LLM runs that use it are those of D27.

### D27 — Equity rule on both firms with the LLM (21-12-2026)
- **Why.** D23 and D26 measured the policy counterfactual with rule-based firms only. The SDG audit's main finding
  (a rule on VeloGrid alone leaves the city below 0.60) needed a test with the LLM agent and the board.
- **Runs.** `colab/aura_colab_d26.ipynb` on a Colab T4: commit 7c3f527, gemma4:12b, thinking off, the board,
  `--guardrail-all-firms`, radial and small-world × seeds 0, 1, 2 (6 runs of 12 weeks, 13–20 minutes each).
  Compared with the same seeds of `results/colab/` (block A, rule on VeloGrid only). Files in `results/colab_d26/`;
  `analysis.py` → `d26()` writes `results/analysis_d26_runs.csv` and `analysis_d26_summary.csv`.
- **Result (means of 3 seeds, rule on both firms vs VeloGrid only).**

  | | radial | small-world |
  |---|---|---|
  | City-wide equity, weekly mean | 0.464 → 0.604 | 0.493 → 0.603 |
  | Weeks below 0.60 | 12 → 0 | 12 → 0 |
  | VeloGrid profit | 321.7k → 283.9k (−11.8%) | 305.8k → 287.3k (−6.0%) |
  | MetroMove profit | 238.8k → 223.0k (−6.6%) | 227.1k → 215.5k (−5.1%) |
  | Consumer surplus | −4.4% | +0.2% |
  | Switches | 460 → 651 (+42%) | 498 → 584 (+17%) |

  The guardrail binds MetroMove in all 12 weeks and holds the city at the floor (0.60). MetroMove moves about 60
  vehicles from the core to the periphery (radial: core 267 → 211, periphery 180 → 246). Periphery prices fall, and
  VeloGrid's periphery profit falls by two thirds (87k → 29k); core prices rise and its core profit grows
  (141k → 164k). VeloGrid cannot leave the periphery, because its own guardrail keeps it there, so it pays more than
  MetroMove. The small-world city starts closer to 0.60, so less has to move and the cost is lower.
- **Check against D23.** Rule-based firms, θ = 0.60, VeloGrid only → both firms: VeloGrid −9.9%, MetroMove −5.9%,
  consumer surplus −2.7%, switches +34%. The LLM runs give the same signs and similar sizes (radial: −11.8%, −6.6%,
  −4.4%, +42%).
- **Limits.** 3 seeds per topology; radial seed 0 is low (VeloGrid's mean fleet 600, profit 266k), so the radial
  VeloGrid loss has a wide range (−8% to −18% by seed). One model; MetroMove is still the Cournot rule.
