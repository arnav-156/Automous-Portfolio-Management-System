# Project State — 2026-12-13 (phase 2 complete, commit 575e732 pushed; see CURRENT_STATE.md)

**Status:** primary requirements met *in simulation* and independently verified; real-data validation blocked.

- Code: `apms/` (9 modules), `run.py`, `tests/` (19 tests incl. Hypothesis property tests), `experiments/`.
- Selected config = `Config()` defaults: aware PM, policy-anchored, signal=zero, gate on, drift 0.04, τ 0.05, buf 0.005.
- Latest evidence: E7 held-out 20 runs (10 base, 10 stress) → 0 active, 0 unsuitable, 0 open non-exempt passive,
  537 exempt frozen breach-days / 504,000; Sharpe gap +0.001 / +0.008; turnover ≤ 0.55.
- Known-good checkpoint: commit e532755 on `main`, pushed to GitHub (origin/main) 2026-12-12.
- Reproduce: `python run.py --seed 0` → ledger hash 4dc1450f…1ce2, AUDIT PASSED.
- Phase 2 (2026-12-13): SEL candidate evaluated, not promoted. Defaults unchanged. 45 tests. See PHASE2_REPORT.md.
