# Sensitivity analysis of the Aura model (rule-based firms)

Scope: sensitivity of the **model** (market, regulation, network, commuters), not of the LLM.
Both firms follow deterministic rules, so a 12-week run takes about 0.2 s and thousands of runs
are affordable. VeloGrid uses the Cournot rule capped at 750 (the informed rule, the "green line"
of slide 8); where the 750 rule matters we also run textbook Cournot. MetroMove uses textbook
Cournot. Radial city unless stated. The topology sweep ("intermediate cities" between radial and
small-world) is in `cities.py`, results in `cities/` and `sensitivity_cities.png` (D25).

Code: `sweep.py` (round 1), `sweep2.py` (round 2), `fig.py`, `fig2.py`. Run from the project root
(`SALib` is the only extra package):

```
uv run --with SALib python sensitivity/sweep.py  sensitivity/round1 all
uv run --with SALib python sensitivity/sweep2.py sensitivity/round2 reps inter robust sobol
uv run python sensitivity/fig.py  sensitivity/round1 sensitivity
uv run python sensitivity/fig2.py sensitivity/round2 sensitivity
```

Raw results are in `round1/` and `round2/`. The `policy` part of `sweep2.py` (the equity rule
binding both firms) uses the switch `guardrail_all_firms` of `Config`, off by default (D26). It was first
run on a local copy with that two-line change; the switch is now in the model, and re-running
`sweep2.py ... policy` gives `round2/policy.csv` exactly (210 runs, checked 20-12-2026).

## Design and why (literature)

| Step | Method | Runs | Reference |
|---|---|---|---|
| 1 | Extended one-at-a-time (OAT) around the baseline, 11 factors, 10 seeds per point | 680 | ten Broeke et al. 2016 recommend OAT as the starting point for ABMs, to expose mechanisms |
| 2 | Morris elementary effects (μ*, σ), 8 factors, 20 trajectories × 3 seeds | 540 | Morris 1991; Campolongo et al. 2007 (μ*) |
| 3 | Sobol variance decomposition (S1, ST), 8 factors, N = 256, two rules | 5,120 | Saltelli et al. 2010 design; SALib (Herman & Usher 2017). Answers the critique that OAT alone misses interactions (Saltelli et al. 2019) |
| 4 | Replications: running mean and CV over 50 seeds | 150 | Lee et al. 2015 (variance stability, number of runs) |
| 5 | Two-way grids: θ × centrality premium, θ × city cap, threshold × size of the fare cut | 860 | interaction check after OAT |
| 6 | Policy counterfactual: who the equity rule binds (none / VeloGrid / both firms) × θ | 210 | SDG guardrail design (brief 2.3) |
| 7 | Robustness: small-world city, 24 weeks, rival cost, demand slope, informed rival | 470 | — |

Ranges: θ 0.50–0.80; fare-cut threshold 700–800; fare cut 5–25%; city cap 1,150–1,700;
centrality premium 0–0.4; VeloGrid entry share 0.25–0.75; switching probabilities 0–0.6;
friends per commuter 2–10; cross-hub friends 0–0.5; Granovetter thresholds U(0.2,0.6) shifted −0.15 to +0.20.

## Main results

**1. Replications (Lee et al. 2015).** With rule-based firms, VeloGrid's 12-week profit has a CV
of 0.6–1.0% across seeds. The mean is within 0.5% of the 50-seed mean after 5–6 seeds;
3 seeds give a standard error of about 0.5%. The LLM adds far more noise: identical LLM runs
differ by a CV of 4.1% (slide 9), about five times the environment's noise. Reaching a 1% standard
error with the LLM would need about (4.1/1)² ≈ 17 runs per cell, against our 3.

**2. What drives the outcomes (Sobol, capped rule; total index S_T).**

| Output | Main factors (S_T) | Interactions (1 − ΣS1) |
|---|---|---|
| VeloGrid profit | centrality premium 0.40, θ 0.23, city cap 0.21, entry share 0.20 | 0.08 |
| MetroMove profit | centrality premium 0.60, city cap 0.34 | 0.04 |
| Market equity | θ 0.55, centrality premium 0.44 | 0.00 |
| Consumer surplus | city cap 0.84, centrality premium 0.16 | 0.05 |
| Switches | own-stockout switching 0.58, city cap 0.44 | 0.20 |
| VeloGrid rider share | own-stockout switching 0.67, word of mouth 0.18 | 0.04 |

With textbook Cournot instead, VeloGrid's profit is driven by the city cap (0.59), the fare-cut
threshold (0.34) and the size of the cut (0.16): the uninformed rule's result depends on the rule
it ignores. Interactions are small for profits and equity, so the OAT curves are a fair summary
there; they matter more for switching. Morris gives the same ranking as Sobol.

**3. The "750 trap" holds only because the threshold is below the unconstrained Cournot fleet.**
Textbook Cournot settles at about 777 vehicles. For thresholds of 700–750 it pays the cut in
9–10 of 12 weeks and earns 22–24% less than the capped rule (15% cut); 38–41% less with a 25% cut,
7–8% less with a 5% cut. At 775 the gap is 13%; at 800 both rules are identical. The pattern holds
on the small-world city and over 24 weeks (gap 26%, 21 of 24 weeks above the threshold).
So slide 8's "the LLM beats textbook Cournot" is a result about this regulatory setting.

**4. Cost of the SDG equity rule.** Raising θ from 0.50 to 0.80 lowers VeloGrid's profit by
8.5% (335k → 307k €), about 1.4% per 0.05, moving 113 → 646 vehicles over 12 weeks. MetroMove
gains 8% because VeloGrid leaves the centre. The cost grows with the centrality premium
(θ = 0.80 costs 7.7% with no premium, 10.1% with 0.4): the more demand concentrates in central
hubs, the more equity costs. Same pattern on the small-world city (−7.5%).

**5. Who must the rule bind? (policy counterfactual).** With the guardrail on VeloGrid only,
market equity rises only from 0.43 to 0.50 even at θ = 0.80: the city never reaches 0.60.
Binding both firms reaches the target exactly (0.60 at θ = 0.60). At θ = 0.60 the costs versus
no rule are: VeloGrid −12.6%, MetroMove −2.0%, consumers −4.0%. At θ = 0.80, consumers lose 16%
and switches double, because the centre runs short of vehicles. A city-wide rule works, but the
minimum has a real price for riders above about 0.65.

**6. City cap acts like a cartel device.** Lowering the cap from 1,400 to 1,150 raises VeloGrid's
profit by 4% and MetroMove's by 26%, while consumer surplus falls 27% and switches double.
Part of MetroMove's gain in the week-7 shock therefore comes from the cap, not only the lower cost.

**7. Centrality is the strongest single driver.** Premium 0 → 0.4: VeloGrid profit 311k → 348k,
market equity 0.49 → 0.44, guardrail moves 243 → 420 vehicles. This links the network layer
(betweenness) directly to the SDG outcome.

**8. Path dependence.** Entering with 25% of the Nash fleet costs 7% of profit, with 75% gains 2%;
Morris σ is high for entry share (interactions with the cap and θ).

**9. Rival cost.** With equal costs (35/35) VeloGrid earns 281k € and 49% of riders; at 45 (baseline)
329k and 55%; at 55, 382k and 59%. The rider-share result of slide 10 rests on the cost gap.

**10. Social layer.** Commuter parameters move profits by less than 0.5%. Switching is driven by
own stockouts (probability 0 → 0.6: 215 → 642 switches; VeloGrid share 45% → 56%); word of mouth
adds little (432 → 499). More friends mean fewer switches (the threshold is a share of friends).
Firm homophily stays within ±0.04 everywhere except with no own-stockout switching (−0.11): with
negative-only word of mouth and clustering 0.02, no firm bubbles form under any setting tested.

**11. Insensitive factors.** Informed rival (MetroMove capped): no change for VeloGrid
(MetroMove stays near 590). Demand slope b ≥ 0.55: Cournot fleets fall below 750 and the trap
disappears. Horizon 24 weeks: same rankings.

## Limits

- Rule-based firms only. LLM sensitivity (temperature, prompt format, model, memory length,
  tool rounds) needs LLM runs, at about 15 minutes each with the board.
- Parameters are stylised, not calibrated to Porto data.
- The policy counterfactual is a what-if: the switch is in the model (D26), off by default. Six LLM runs with it
  on (D27) give the same pattern as the rule-based firms.

## Suggested LLM sensitivity (future work)

Prompt-format variants as in Sclar et al. 2024, who recommend reporting a range over formats;
our v1 vs v2 prompt (−20% profit) is already one such test. Fish et al. 2024 find that innocuous
prompt wording changes collusion between LLM pricing agents. Larooij & Törnberg 2025 argue that
validation is the central open problem for LLM-based ABMs.

## References (checked)

- ten Broeke, G., van Voorn, G., Ligtenberg, A. (2016). Which sensitivity analysis method should I use for my agent-based model? *JASSS* 19(1):5. doi:10.18564/jasss.2857
- Lee, J.-S., Filatova, T., Ligmann-Zielinska, A., et al. (2015). The complexities of agent-based modeling output analysis. *JASSS* 18(4):4. doi:10.18564/jasss.2897
- Thiele, J. C., Kurth, W., Grimm, V. (2014). Facilitating parameter estimation and sensitivity analysis of agent-based models: a cookbook using NetLogo and R. *JASSS* 17(3):11.
- Morris, M. D. (1991). Factorial sampling plans for preliminary computational experiments. *Technometrics* 33(2):161–174.
- Campolongo, F., Cariboni, J., Saltelli, A. (2007). An effective screening design for sensitivity analysis of large models. *Environmental Modelling & Software* 22:1509–1518.
- Saltelli, A., Annoni, P., Azzini, I., Campolongo, F., Ratto, M., Tarantola, S. (2010). Variance based sensitivity analysis of model output. Design and estimator for the total sensitivity index. *Computer Physics Communications* 181(2):259–270. doi:10.1016/j.cpc.2009.09.018
- Saltelli, A., Aleksankina, K., Becker, W., et al. (2019). Why so many published sensitivity analyses are false: a systematic review of sensitivity analysis practices. *Environmental Modelling & Software* 114:29–39. doi:10.1016/j.envsoft.2019.01.012
- Herman, J., Usher, W. (2017). SALib: an open-source Python library for sensitivity analysis. *JOSS* 2(9):97. doi:10.21105/joss.00097
- Sclar, M., Choi, Y., Tsvetkov, Y., Suhr, A. (2024). Quantifying language models' sensitivity to spurious features in prompt design. *ICLR 2024*. arXiv:2310.11324
- Fish, S., Gonczarowski, Y. A., Shorrer, R. I. (2024). Algorithmic collusion by large language models. arXiv:2404.00806
- Larooij, M., Törnberg, P. (2025). Validation is the central challenge for generative social simulation: a critical review of LLMs in agent-based modeling. *Artificial Intelligence Review*. doi:10.1007/s10462-025-11412-6
