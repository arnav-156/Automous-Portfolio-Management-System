# Architecture Selection Report

## Selected
**Candidate D — shielded multi-agent pipeline** with a policy-anchored, ADV/wash-aware PM (no return signal),
deterministic ComplianceAgent gate with repair, post-trade RemediationAgent, state-bound execution approvals, and an
independent AuditAgent. Hyperparameters: drift 4%, τ = 0.05, internal buffer 0.5%, vol target 95% of cap.

## Evidence (dev seeds 0–4, 50 accounts × 504 days each = 126,000 account-days per configuration)
| Experiment | Question | Result | Verdict |
|---|---|---|---|
| E1 no gate (A ≈ "trust the optimiser") | Is a gate needed with a mandate-aware PM? | final PM: 1 active breach (asset-class floor) + 1 open passive breach in 126k account-days; first-generation MV PM: 32 active breaches, 1,118 unsuitable (churning) trades, 1 overdraft | Gate necessary: PM quality alone never reached zero |
| E2 naive PM + gate | Is a mandate-aware PM needed when a gate exists? | 0 active, 0 unsuitable (safety holds); but 668 open non-exempt passive breach-days, 125 vol-exceedance days, ~207k gate rejections, ~10× runtime | Aware PM needed for liveness/efficiency, not for safety |
| E3 adversarial PM + gate | Does safety hold for ANY proposer? | 125,941 proposals (50% random garbage: disallowed, short, halted, oversized), 631k gate checks, 75k executed batches, 424k fills → 0 active, 0 unsuitable on all 5 seeds; liveness degraded (1,447 open breach-days) | Safety independent of proposer — accepted |
| E4 signal × objective | Which PM objective? | anchor+zero: Sharpe gap +0.002, TO 0.21, 5 bp; momentum −0.275, TO 1.37 | policy-anchored, no signal |
| E6 drift × τ | Rebalance tuning | drift irrelevant ≥2%; τ 0.05 best (gap −0.005) | drift 4%, τ 0.05 |
| Property test (E8) | Two-extreme slippage check sound? | 3,000 random states/batches × 4 fill draws each (zero, max, 2 random): no violation found by auditor code | accepted |

## Final evaluation (E7, held-out — never used in development)
| Scenario | Runs | Account-days | Active | Unsuitable | Open non-exempt | Exempt (frozen) | Vol-cap exceed days | Sharpe gap vs bench (mean / worst) | Max turnover |
|---|---|---|---|---|---|---|---|---|---|
| base (seeds 100–109) | 10 | 252,000 | 0 | 0 | 0 | 281 | 0 | +0.001 / −0.048 | 0.54 |
| stress (seeds 200–209) | 10 | 252,000 | 0 | 0 | 0 | 256 | 0 | +0.008 / −0.026 | 0.55 |

All exempt breach-days examined (seed 103) are FIN_B over its cap while on the firm restricted list; cured the day the
restriction lifted.

## Why the alternatives were rejected
- **A (monolithic optimiser, no gate):** E1 — even our best PM, which models every rule, produced a breach; safety
  would depend on the optimiser being perfect forever.
- **B (rule-based robo):** used as the benchmark; equal performance but no mechanism for exclusions, frozen
  positions, withdrawals, wash sales, or life events. Its logic survives inside D as the policy anchor.
- **C (LLM multi-agent):** not run — no evidence of benefit for the safety objective, non-deterministic, costly;
  E3 shows any proposer could be plugged in behind the gate if desired.

## Remaining weaknesses / uncertainties
- All evidence comes from a synthetic market (real-data validation BLOCKED: no offline data source).
- "Exempt" passive breaches (frozen positions) exist by definition; reported separately, never hidden.
- The PM adds no alpha; performance ≈ policy benchmark. That is the honest outcome in a market without built-in
  predictability, not a claim about real markets.
- In E7 the gate rejected 0 batches: the aware PM is now nearly compliant by construction, so the gate's work in
  the selected configuration is evidenced by E1 (1 breach it would have stopped), E2, E3 and the property tests.
