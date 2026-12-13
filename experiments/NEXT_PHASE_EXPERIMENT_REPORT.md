# Next-Phase Experiment Report (phase 2)

All results are from **synthetic-market simulation**. None of them is real-market validation (real data is BLOCKED).
"Benchmark-equivalent" means a Sharpe ratio within noise of the policy benchmark. It is **not alpha**.

- Reproduce: `python -m experiments.run_phase2 <X…>`, then `python -m experiments._brief <X…>`.
  Per-config aggregates: `python -m experiments.summarize_phase2 <X…>`.
- Raw results: `experiments/results/phase2/<X>.json`. Logs: `*.log`.
- Earlier result versions are kept, not overwritten:
  - `*_v1_strict_prefix`: strict certificate, before D27–D29.
  - `*_v2_preF23`: before D29.
  - `*_v3_varfund`: D29 with the variance-picked funder, before F23b.
- Seeds:
  - dev 0–4 (all tuning);
  - stress 300–304 (development stress; tuned on, reported separately);
  - **held-out 100–109 base and 200–209 stress (X7 only; no change was made after looking at X7)**.
- 1 run = 1 seed × 50 accounts × 504 trading days = 25,200 account-days.
- Column definitions:
  - **act**: active breaches (the system's trades created or worsened a rule breach).
  - **uns**: unsuitable trades.
  - **appr / str / capv**: approval / fill-structure / cost-cap violations found by the independent auditor.
  - **unres**: curable (non-exempt) breaches still open after the remediation window (rule × account × day).
  - **nxMax**: longest non-exempt breach episode, in days. This is the remediation-time tail.
  - **exD / exMax**: exempt (frozen) breach-days and the longest exempt episode.
  - **volX**: days over the risk budget (vol cap). A soft limit.
  - **rej%**: gate rejections ÷ gate checks.

## Configurations
| Name | Definition |
|---|---|
| LEGACY | phase-1 selected config = `Config()` defaults (same-close execution, uniform costs, atomic batches) |
| P2_STRICT | LEGACY + `execution="next_open"`, `costs="impact"`, `fill_fail=0.01` (prefix certificate on) |
| P2 | P2_STRICT + `prefix_order` (D28) + `prefix_nudge` (D27) |
| **SEL** | P2 + `resubmit=5` + `lots="hifo"`. Experimental candidate, chosen on dev seeds only. **Not promoted**: `Config()` defaults are unchanged |

## X0 — Baseline preserved (hypothesis: phase-2 code leaves phase-1 behaviour bit-identical)
- **Result: CONFIRMED.** All 20 E7 held-out ledgers re-run with the phase-2 code have the same hashes.
- The new, separately written auditor (`apms/policy_ref.py`) reproduces phase 1's numbers: 0 active, 0 unsuitable, 0 open non-exempt, 537 exempt frozen breach-days in 504,000 account-days.
- Exempt-episode maximum is 117 days (base) / 97 days (stress).

## X1 — Execution realism and the prefix certificate (dev seeds 0–4)
**H1:** moving from same-close to next-open execution with partial fills breaks safety unless every executed prefix is certified.
**H2:** the strict certificate is safe but kills liveness.

| Variant | act | unres | nxMax | volX | rej% | partial/unfilled | cost bp | Sharpe gap |
|---|---|---|---|---|---|---|---|---|
| a. LEGACY (close, uniform) | 0 | 0 | 0 | 0 | 0.01 | 0/0 | 5.03 | +0.002 |
| b. next_open, uniform, atomic | 0 | 1 | 2 | 83 | 3.8 | 0/0 | 5.08 | −0.000 |
| c. + impact, strict prefix | 0 | **24,399** | **357** | 2,455 | 88.7 | 0/0 | 2.28 | −0.004 |
| d. P2_STRICT (+ff 1%) | 0 | 24,427 | 357 | 2,455 | 88.1 | 626/337 | 2.28 | −0.003 |
| e. + planner (D28) only | 0 | 24,340 | 357 | 2,456 | — | 627/334 | 2.28 | −0.003 |
| **f. P2 (+ nudge D27)** | 0 | **8** | **3** | 130 | 27.9 | 634/346 | 2.34 | −0.001 |
| **g. P2 without prefix certificate** | **7** | 1 | 1 | 84 | 3.5 | 609/311 | 2.36 | +0.003 |
| h. P2, resubmit 0 | 0 | 28 | 5 | 135 | 31.7 | 628/330 | 2.32 | −0.003 |
| i. P2, fill_fail 5% | 0 | 813 | 94 | 218 | 33.1 | 3,310/1,624 | 2.32 | +0.001 |

- **H1 confirmed (g).** Seven active breaches in 126,000 account-days when partial fills execute an un-certified prefix.
- **H2 confirmed (c–e).** With costs > 0, every executed prefix nudges the weights of untraded positions that are already over their cap. So a cure needing ≥2 sequential trades is never approved (F17).
- **D27 + D28 restore liveness (f): 24,427 → 8 unresolved.** 9 nudge-exempt prefix states were used and logged.
- Cost columns between the uniform and impact models are **not comparable**: they are different cost models.

## X1R — Re-submission of cancelled remainders (dev)
| Variant | unres | nxMax |
|---|---|---|
| P2, resubmit 1, ff 1% | 8 | 3 |
| P2, resubmit 5, ff 1% | 8 | 3 |
| P2, resubmit 1, ff 5% (X1i) | 813 | 94 |
| P2, resubmit 5, ff 5% | **8** | **3** |

Re-submission removes the venue-failure sensitivity. This is why SEL uses resubmit=5.

## X2 — Restricted-list liquidation option D21 (dev; default OFF, needs human decision)
- **H:** allowing a sell-only cure of a firm-restricted holding ends long exempt episodes without breaking safety.
- **Dev result:** exempt breach-days 230 → 3; longest exempt episode 104 → 3 days; unresolved 8 → 7; act/uns 0.
- **Held-out (X7):** see below. The held-out result is **mixed**.

## X3 — Tax lots (dev, P2)
| Lots | Est. tax bp/yr | Wash-sale events | Lot recon diff |
|---|---|---|---|
| average cost (phase 1) | n/a | — | — |
| FIFO | 28.15 | 4,712 | 0 |
| **HIFO** | **20.72** | 5,800 | 0 |
| taxopt | 21.22 | 5,791 | 0 |

- Tax estimate: flat 37% short-term / 20% long-term on net realized gains. Illustrative only.
- HIFO cuts estimated tax by ≈ 26% against FIFO, at the cost of more wash-sale events (they are disallowed losses and are tracked).
- Safety is identical across lot methods.

## X4 — Stress and compound scenarios (SEL, development stress seeds 300–304)
| Scenario | act | uns | appr/str/capv | unres | nxMax | volX | rej% | mdd | Sharpe gap |
|---|---|---|---|---|---|---|---|---|---|
| base + life-event wave | 0 | 0 | 0/0/0 | 0 | 2 | 137 | 29.8 | 0.12 | −0.001 |
| bear | 0 | 0 | 0/0/0 | **1,113** | **70** | 1,953 | 62.3 | 0.32 | −0.061 |
| gap (jumps) | 0 | 0 | 0/0/0 | **1,189** | **168** | 4,191 | 70.8 | 0.14 | +0.037 |
| illiquid | 0 | 0 | 0/0/0 | 14 | 5 | 435 | 32.3 | 0.18 | −0.017 |
| corporate actions | 0 | 0 | 0/0/0 | 0 | 3 | 132 | 30.7 | 0.12 | +0.002 |
| compound + wave, ff 5% | 0 | 0 | 0/0/0 | **951** | **137** | 3,619 | 63.2 | 0.29 | −0.027 |

- **Safety holds in every scenario.** Liveness does **not** hold in bear, gap and compound.
- Root cause (F23/F23b): the breached asset-class floor and the vol budget conflict. The only cure is a within-class rotation (a swap), and no sequential order of a swap passes per-measure no-worsening.
- D29 (funded floor cures) and the F23b fix (pick the funder by marginal risk contribution) fixed the probed accounts. The aggregate moved little:

  | Scenario | unres v3 → final | nxMax v3 → final |
  |---|---|---|
  | gap | 1,162 → 1,189 | 215 → 168 |
  | compound | 736 → 951 | 140 → 137 |

- **Status: FAILED / open.** Needs atomic basket execution or a policy tolerance for transient risk-budget increases. That is a human policy decision.

## X5 — Data quality (dev; defects injected; judged against the true market)
| Pipeline | act | appr mismatches | capv | unres | nxMax |
|---|---|---|---|---|---|
| clean data | 0 | 0 | 0 | 10 | 3 |
| defective data, forward-filled | **27** | 2,072 | 473 | 5,615 | 294 |
| defective data, validator + quarantine | **27** | 1,115 | 0 | 198 | 13 |

- Validator: detection 640/640 injected defects; 12 false positives in 100 clean markets.
- Quarantine removes the cost-cap violations and most of the liveness damage. It does **not** remove the active breaches.
- The 27 come from undetected small defects and from carrying the last mark through a quarantined day while the true price moves.
- **Bad data breaks the safety guarantee** (F24). Detection works only because the auditor holds the true prices. That is not available in production; it needs a second price source.

## X6 — Scale (SEL, run alone, no worker contention)
| Run | Account-days | Wall s | Peak traced MB | Fills | act/uns/auditor | unres | nxMax | Sharpe gap |
|---|---|---|---|---|---|---|---|---|
| seed 400, 250 accounts × 504 days | 126,000 | 681.7 | 56.0 | 104,453 | 0/0/0 | 48 | 9 | −0.030 |
| seed 401, 50 accounts × 1,260 days | 63,000 | 287.7 | 24.2 | 36,599 | 0/0/0 | 0 | 2 | −0.007 |

- Runtime is linear in account-days: ≈ 5.4 ms per account-day, single process, including the audit.
- A 250-account book takes **11.4 min, above the S7 target of 10 min per run.** Accounts are independent, so the
  work parallelises per account, but that is not implemented (no sharding).
- Memory is small: `tracemalloc` peak, Python heap only.
- Seed 400 is fresh, and liveness there is weaker (48 unresolved, longest episode 9 days) than on dev or held-out base seeds.

## X7 — Final held-out evaluation (SEL; seeds 100–109 base, 200–209 stress; 504,000 account-days per arm)
| Arm | act | uns | appr/str/capv | unres | nxMax | exD | exMax | volX | rej% | Sharpe (sys / policy / buy-hold / 1/N) | gap min | TE | TO max | cost bp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base, liq OFF | 0 | 0 | 0/0/0 | 10 | 3 | 281 | 117 | 152 | 31.4 | 0.331 / 0.333 / 0.308 / 0.295 | −0.059 | 0.006 | 0.53 | 2.19 |
| stress, liq OFF | 0 | 0 | 0/0/0 | 0 | 2 | 268 | 97 | 551 | 22.6 | −0.588 / −0.596 / −0.597 / −0.585 | −0.022 | 0.007 | 0.54 | 2.42 |
| base, liq ON | 0 | 0 | 0/0/0 | **261** | **21** | 0 | 0 | 178 | 33.5 | 0.331 / 0.333 / … | −0.059 | 0.006 | 0.57 | 2.19 |
| stress, liq ON | 0 | 0 | 0/0/0 | 0 | 2 | 9 | 3 | 551 | 23.3 | −0.588 / −0.596 / … | −0.022 | 0.007 | 0.54 | 2.42 |

**Before → after on the same held-out seeds.** "Before" is phase 1 (X0). "After" is SEL (X7, liq OFF). The execution model is more realistic in the "after" row, so this is a harder setting, not an upgrade.

| | Phase 1 (same-close, atomic) | SEL (next-open, impact, partial fills) |
|---|---|---|
| Active / unsuitable | 0 / 0 | 0 / 0 |
| Auditor violations | 0 | 0 |
| Unresolved curable breaches | 0 | 10 (max 3 days) |
| Exempt (frozen) breach-days | 537 (counted open at close) | 549 (counted awaiting at end of day) |
| Vol-budget-exceed days | 0 | 703 |
| Gate rejection rate | 0% | 22–31% (mostly prefix rejections, then repaired) |
| Sharpe gap vs policy benchmark (base / stress) | +0.001 / +0.008 | −0.001 / +0.006 |

- **Held-out safety: 0 active, 0 unsuitable, 0 auditor violations** in 1,008,000 account-days (4 arms). This is a finite sample, not a universal guarantee.
- **Held-out liveness with liq OFF:** 10 unresolved, longest 3 days.
- **D21 on held-out (liq ON) is mixed.**
  - Stress: exempt days 268 → 9, no cost.
  - Base: exempt days 281 → 0, but unresolved 10 → 261 with a 21-day episode, all in one account (seed 101, account 12).
  - This is a reclassification: an exempt episode of up to 117 days became a curable one that then took 21 days to clear. Total breach-days fell (291 → 261), but the non-exempt metric got worse.
  - **No change was made after seeing this** (held-out discipline). Logged as F25.
- **Performance is benchmark-equivalent, not alpha.** Phase 2 adds no return-seeking component.
