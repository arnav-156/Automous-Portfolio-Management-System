# Current State — 2026-12-13 (end of phase 2)

**Production config:** `Config()` defaults = phase 1. Unchanged, bit-identical (X0).
**Phase-2 candidate:** `experiments/run_phase2.py:SEL`. Experimental only, **not promoted**.
It adds:
- next-open execution
- square-root impact costs, 1% venue failure
- prefix certificate, with D27 nudge + D28 planner
- resubmit 5
- HIFO lots
- D29 MRC-funded floor cures

**Evidence (synthetic market only):**
- **Held-out X7:** 0 active, 0 unsuitable, 0 auditor violations over 1,008,000 account-days.
  - Liveness: 10 unresolved (≤3 d) base, 0 stress.
  - Sharpe is benchmark-equivalent (gap −0.001 / +0.006). Not alpha.
- **Stress X4:** safety 0/0/0 in all 6 scenarios. Liveness FAILS in bear/gap/compound (F23b, episodes up to 168 d).
- **Data quality X5:** bad marks → 27 active breaches even with validator + quarantine (F24).
- **Scale X6:** 250 accounts = 682 s / 56 MB. That is over the 10-min target; no sharding.

**Open human decisions:**
- D21 restricted liquidation (regulatory basis; F25 held-out regression).
- D27 nudge semantics.
- A tolerance or atomic baskets for the floor-vs-vol swap (F23b).
- Real-data licence.
- Commit / no commit: phase-2 work is uncommitted on `main`. Last commit e532755 is pushed.

**Tests:** 45 pass (`python -m pytest tests -q`, ~3 min). **Mutation suite:** 18/18 (verification/mutation_results.md).
