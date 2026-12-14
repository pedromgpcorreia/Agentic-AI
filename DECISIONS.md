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
| O1 | Price as a decision | Fleet only for now; bounded price adjustment (±20%) is level 3 | O |
| O2 | Charging network | Not modelled; level 4 if time allows | O |
| O3 | LLM "board" (Regulator + Managing Partner with CrewAI) | Deterministic today; CrewAI board is the next step | O |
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
- **Revisit.** Entry share is arbitrary; test 0.25 and 0.75 in the sensitivity analysis.

### D4 — Topologies
- **Decision.** Same 10 hubs, two edge structures: radial (all linked to Trindade + 3 outer links) and Watts–Strogatz (k=4, p=0.3, seed fixed).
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
- **Revisit.** Switch probabilities and thresholds are assumed, not measured → one-at-a-time sweep with ≥ 10 seeds.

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
