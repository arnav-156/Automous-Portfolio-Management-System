# Experiment History

Environment: Python 3.13.5, numpy 2.3.4, scipy 1.16.3, scikit-learn 1.7.2, Windows 11, 12 cores.
Raw results (per run, with config + ledger hash): `experiments/results/*.json`. Tables: `experiments/RESULTS.md`
(`python -m experiments.summarize`). Dev seeds 0–4; held-out 100–109 (base) and 200–209 (stress) used only in E7.

## Superseded runs (code bugs; results discarded, lessons kept)
- E1/E4 first pass (pre-D8..D15): E4 showed 5–2256 open passive breaches per 5 seeds → traced to F6–F9.
  E1 first pass (old MV objective, no gate): 0–24 active breaches, 103–324 unsuitable trades per run; all
  unsuitable trades were turnover-cap (churning) violations; active breaches: position caps, max groups, cash floor,
  one overdraft.

## E4 — signal × objective ablation (final code; 6 configs × 5 dev seeds)
| signal | anchor | active | unsuitable | open non-exempt | Sharpe gap vs bench | turnover | cost bp/yr | vol |
|---|---|---|---|---|---|---|---|---|
| zero | F | 0 | 0 | 0 | −0.036 | 0.39 | 6.5 | 5.4% |
| prior | F | 0 | 0 | 0 | −0.045 | 0.46 | 7.4 | 6.1% |
| prior_mom | F | 0 | 0 | 0 | −0.275 | 1.37 | 19.0 | 6.8% |
| **zero** | **T** | 0 | 0 | 0 | **+0.002** | **0.21** | **5.0** | 8.6% |
| prior | T | 0 | 0 | 0 | +0.016 | 0.46 | 7.8 | 11.1% |
| prior_mom | T | 0 | 0 | 0 | −0.109 | 0.94 | 13.4 | 11.2% |
Hypothesis "shrunk signals ≈ no signal; momentum hurts" — accepted. Selected anchor=T, signal=zero (D15).
(Pre-D12 the prior_mom/anchor config had 439 vol-cap exceedance days; after D12: 0.)

## E6 — drift threshold × turnover penalty (anchor, zero; 12 configs × 3 seeds)
All 36 runs: 0 active / 0 unsuitable / 0 open non-exempt. Drift ∈ {0.02..0.08} has no measurable effect
(triggers dominated by monthly flows + quarterly reviews). τ: 0.05 → gap −0.005, TO 0.21; 0.2 → −0.047, 0.24;
1.0 → −0.147, 0.17. Selected drift 0.04, τ 0.05 (unchanged).

## E1 — no gate (selected PM, dev seeds; 126,000 account-days)
1 active breach (asset-class floor), 0 unsuitable, 1 open non-exempt passive. Gate necessary.

## E2 — naive PM + gate
0 active, 0 unsuitable; 668 open non-exempt breach-days, 125 vol-exceed days, ~207k rejections, ~340 s/run.

## E3 — adversarial PM + gate
125,941 proposals, 631,270 gate checks, 75,056 batches, 423,532 fills: 0 active, 0 unsuitable. 1,447 open
non-exempt breach-days (liveness depends on proposer quality).

## E7 — held-out evaluation (selected config; seeds 100–109 base, 200–209 stress; 504,000 account-days)
0 active, 0 unsuitable, 0 open non-exempt, 0 vol-exceed days, 0 withdrawal shortfalls; 537 exempt (frozen).
Sharpe gap mean +0.001 (base) / +0.008 (stress), worst −0.048; max turnover 0.55; vol within cap 100%.
Gate rejections 0 and remediation 0 in E7 — the aware PM is compliant by construction on these seeds.

## Phase 2 (2026-12-13) — full report: experiments/NEXT_PHASE_EXPERIMENT_REPORT.md
- **X0:** phase-1 held-out re-run → 20/20 ledger hashes identical. The new auditor reproduces 0 / 0 / 0 / 537 exempt.
- **X1 (dev):**
  - Next-open + partial fills without the prefix certificate → **7 active**.
  - Strict certificate → 24,4xx unresolved, 357-day episodes (F17).
  - D27 + D28 → 8 unresolved, 3 days.
- **X1R:** resubmit 5 removes venue-failure sensitivity (ff 5%: 813 → 8).
- **X2:** D21 restricted liquidation, dev: exempt days 230 → 3.
- **X3:** HIFO 20.7 vs FIFO 28.2 bp/yr estimated tax. Lot recon 0.
- **X4 (stress seeds 300–304, SEL):** safety 0/0/0 everywhere. Liveness fails in bear / gap / compound: 1,113 / 1,189 / 951 unresolved (F23/F23b).
- **X5:** bad data → 27 active even with quarantine (F24). Validator 640/640, 12 FP.
- **X6:** 250 accounts 682 s, 56 MB. 1,260 days 288 s.
- **X7 (held-out 100–109 / 200–209, SEL):**
  - 0 active / 0 unsuitable / 0 auditor violations.
  - Unresolved 10 (≤3 d) base, 0 stress.
  - With D21: base unresolved 10 → 261 (F25).
