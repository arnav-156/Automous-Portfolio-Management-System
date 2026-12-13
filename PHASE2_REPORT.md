# APMS — Phase 2 Report (2026-12-13)

`FINAL_REPORT.md`, the phase-1 report, is unchanged. All results here come from **synthetic-market simulation**. None of them is real-market validation.

## 1. What phase 2 set out to do
Phase 1 proved the shielded pipeline: zero breaches under same-close, atomic execution. Phase 2 tested whether that guarantee survives realistic conditions, and added the operational features a real book needs:

- next-open execution, market-impact costs, venue failures and partial fills;
- a policy spec written independently of the engine, for the auditor;
- corporate actions and tax lots;
- data-quality handling;
- the restricted-list liquidation question;
- deliberate-defect testing, stress, compound scenarios, scale, and a final held-out evaluation.

Research: `research/NEXT_PHASE_RESEARCH.md`. Roadmap: `planning/NEXT_PHASE_ROADMAP.md`. Design: `planning/NEXT_PHASE_ARCHITECTURE.md`.

## 2. Key findings
1. **Partial fills break the phase-1 guarantee.** Without a new safeguard, next-open execution with partial fills produced **7 active breaches** in 126,000 account-days (X1g).
   - Fix: a **prefix certificate**. The gate proves that every executable prefix of a batch is safe at both cost extremes. Execution cancels the rest of a batch after a partial fill, and the remainder is re-gated.
   - Proof: ARCH §3. Property tests and mutation row 13 cover it.
2. **The strict certificate kills liveness** (F17): 24,4xx unresolved curable breaches, 357-day episodes. Three changes restored liveness on base books (X1f/X1R: 8 unresolved, ≤3 days):
   - D27, a bounded, logged nudge exemption at intermediate prefixes only. **Needs human sign-off.**
   - D28, a prefix-safe order planner.
   - Re-submission of cancelled remainders.
3. **Held-out (X7, SEL):** 0 active, 0 unsuitable, 0 auditor violations over 1,008,000 account-days.
   - Liveness: 10 unresolved (≤3 days) on base seeds, 0 on stress.
   - Sharpe is benchmark-equivalent (gap −0.001 / +0.006). **This is not alpha.**
4. **Stress liveness FAILS** in the bear, gap and compound scenarios (X4: 951–1,189 unresolved, episodes up to 168 days). Safety still holds there (0/0/0).
   - Root cause (F23b): when the breached asset-class floor also carries the risk budget, the only cure is a swap. No sequential order of a swap passes per-measure no-worsening.
   - Two fixes were tried: D29 funded cures, and a funder picked by marginal risk contribution. They fixed the probed accounts but not the aggregate.
   - The general fix needs **atomic basket execution or a policy tolerance**, which is a human decision.
5. **Bad data breaks safety** (F24, X5): 27 active breaches, even with validator + quarantine. The validator found 640/640 injected defects.
   - The auditor detects the effect only because it holds the true prices.
   - Production needs a second price source and a pre-trade price-tolerance check.
6. **Restricted liquidation (D21) is mixed.**
   - Dev: exempt days 230 → 3.
   - Held-out base: exempt days 281 → 0, but unresolved 10 → 261 in one account (F25).
   - The regulatory basis was not found. It stays OFF.
7. **Tax lots:** HIFO lowers estimated tax 28.2 → 20.7 bp/yr against FIFO. Rates are flat and illustrative. Lot replay reconciles exactly.
8. **Scale:** 250 accounts × 504 days takes 682 s single-process and 56 MB, which is **over the 10-minute target**. There is no sharding yet. Safety is 0/0/0 at scale.
9. **Verification:**
   - 45 tests pass; mutation suite 18/18.
   - The first mutation pass found weak test generators.
   - A harness bug that counted crashes as detections was found and fixed (D31).

## 3. Before → after (same held-out seeds 100–109 / 200–209)
| Metric | Phase 1 (`Config()`, same-close, atomic) | Phase-2 SEL (next-open, impact, partial fills, 1% venue failure) |
|---|---|---|
| Active breaches / unsuitable trades | 0 / 0 | 0 / 0 |
| Auditor approval / structure / cost-cap violations | 0 / 0 / 0 | 0 / 0 / 0 |
| Unresolved curable breaches (longest episode) | 0 | 10 (3 days) |
| Exempt frozen breach-days | 537 | 549 |
| Days over the risk budget (soft) | 0 | 703 |
| Gate rejection rate | 0% | 23–31% (mostly prefix rejections, later repaired) |
| Sharpe gap vs policy benchmark | +0.001 / +0.008 | −0.001 / +0.006 |
| Cost bp (different cost models — not comparable) | 4.7 / 5.2 (uniform) | 2.2 / 2.4 (impact) |

The phase-2 setting is **harder**, not better. The point of the comparison: safety is preserved under realistic execution, while liveness is slightly weaker.

## 4. Status of claims
Full register: `project_memory/CLAIM_REGISTER.md` (P1–P22).

| Status | Claims |
|---|---|
| **VERIFIED** | baseline preserved; prefix certificate sound; held-out and stress safety; approvals bound; corporate actions; tax lots; validator detection; mutation 18/18 |
| **PARTIALLY VERIFIED** | D21; scale; tamper-evidence (hash not keyed) |
| **FAILED** | strict-certificate liveness (fixed); stress liveness (open); safety on bad data (open) |
| **UNVERIFIED** | two-person spec independence; regulatory acceptance of D8 / D21 / D27 |
| **BLOCKED** | real-market validation |

## 5. Unresolved issues
| ID | Issue |
|---|---|
| F23b | floor-vs-vol swap liveness under stress |
| F24 | data quality is a safety input |
| F25 | D21 slow cures on held-out |

Also open:
- The generic soundness generator is weak for certificate removal.
- No keyed approval signatures.
- No sharding.
- The auditor-side D27 rule has no dedicated mutant.

## 6. Recommended next phase (priority order)
1. **Human decisions:**
   - D27 semantics;
   - D21;
   - an F23b policy (a tolerance, or atomic baskets);
   - whether to promote SEL.
2. **Atomic basket execution** prototype for F23b, evaluated on stress seeds. Then a **fresh held-out set** (seeds 500+); X7's seeds are now spent for this question.
3. **A second price source** plus a gate price-tolerance check (F24). Re-run X5.
4. **Keyed approval signatures** and **per-account sharding**.
5. **Real-data validation**, once a licensed data source is approved.

## 7. Reproduce
```
python -m pytest tests -q                                   # 45 tests
python run.py --seed 0                                      # phase-1 baseline, hash 4dc1450f…1ce2
python run.py --seed 0 --execution next_open --costs impact --fill-fail 0.01 --prefix-order --prefix-nudge --resubmit 5 --lots hifo
python -m verification.mutation_suite                       # 18 deliberate defects
python -m experiments.run_phase2 X0_legacy_reaudit X1_execution X1R_resubmit X2_restricted X3_lots X4_stress X5_data_quality X6_scale X7_heldout
python -m experiments._brief X7_heldout                     # compact tables
```
