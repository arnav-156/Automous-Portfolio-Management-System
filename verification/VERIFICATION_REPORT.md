# Verification Report

Verification methods: independent AuditAgent (separate code path, sklearn risk model) on every run; Hypothesis
property tests of the gate checked with auditor code; unit/integration/mutation tests; held-out seeds and a stress
scenario never used during development.

## Test suite (`python -m pytest tests -q`) — 19 passed
| Test | What it shows |
|---|---|
| test_approved_batches_are_safe_for_every_fill (Hypothesis, 3,000 examples) | gate-approved ⇒ no trade-level failure and no created/worsened violation at zero, max and random slippage, judged by auditor code |
| test_mandate_matches_independent_eligibility (300 examples) | compiled mandate eligibility == auditor's re-derivation from raw profile |
| test_ledoit_wolf_matches_sklearn | engine Σ == sklearn Σ (1e-12) — auditor's vol checks are comparable |
| test_reproducible | identical ledger hash for identical seed |
| test_no_lookahead | perturbing prices after day 40 leaves every fill on days ≤ 40 unchanged |
| test_small_run_audits_clean | end-to-end audit clean; engine/auditor value reconciliation < 1e-6 |
| test_execution_refuses_unapproved_tampered_and_reused, test_stale_approval_rejected_after_state_change | execution path cannot be bypassed |
| test_gate_blocks_unsuitable_buys (4 cases), test_gate_blocks_wash_sale_and_short_and_halt | each trade-level rule |
| test_gate_allows_cure_but_not_worsening, test_wash_sale_yields_to_breached_asset_class_floor | cure semantics, D9 |
| test_remediation_cures_small_account_equity_shortfall, test_pm_failure_does_not_stop_the_book | liveness under PM failure |
| test_auditor_detects_injected_violations | mutation test: auditor is not vacuous |
| test_default_config_has_gate_on | the E1 ablation switch is off by default |

## Claim-to-evidence register
| # | Claim | Evidence | Status |
|---|---|---|---|
| C1 | 0 active breaches, 50 accts × 504 days | E7: 20 held-out runs (504,000 account-days, 370,823 fills) -> 0; every gated dev config (E2, E3, E4, E6) -> 0 | VERIFIED (in simulation) |
| C2 | 0 unsuitable trades | same runs -> 0 (auditor re-derives eligibility, halts, restricted lists, ADV, wash sale, turnover) | VERIFIED (in simulation) |
| C3 | 0 non-exempt passive breaches open at EOD | E7 -> 0; 537 exempt frozen-position breach-days (0.11%), all examined ones = FIN_B on firm restricted list | VERIFIED under the stated exemption definition (D8); a stricter reading that counts frozen positions would FAIL |
| C4 | Safety independent of the proposer | E3 adversarial PM: 0 active / 0 unsuitable over 125,941 proposals, 5 seeds | VERIFIED (safety); liveness NOT guaranteed for bad proposers |
| C5 | Gate sound for every fill within the slippage bound | property test + derivation (ARCH §5) | VERIFIED (within model: slippage ≤ stated bound) |
| C6 | Execution cannot bypass compliance | 3 tests (unapproved, tampered, reused, stale) | VERIFIED |
| C7 | Reproducible | ledger hash test; hashes stored per run in results JSON | VERIFIED |
| C8 | No look-ahead | perturbation test | VERIFIED (for prices/returns; same-bar execution is a documented modelling choice) |
| C9 | Realised vol within risk cap for ≥90% of accounts (S4) | E7: 100% of accounts in every run | VERIFIED |
| C10 | Performance within 0.15 Sharpe of policy benchmark (S6) | E7: mean gap +0.001 (base), +0.008 (stress); worst run -0.048 | VERIFIED (no alpha: performance ~ benchmark) |
| C11 | Turnover ≤ 150%/yr all accounts (S5) | E7 max 0.55; discretionary rolling cap enforced by gate, auditor finds 0 violations; mandated cures exempt by design (adversarial PM reached 1.74 total) | VERIFIED for selected config |
| C12 | Runtime < 10 min per full run (S7) | 10–25 s single run, up to 55 s under 12-way parallel load (+~3 s audit) | VERIFIED |
| C13 | Works on real market data | no offline data source / licence | BLOCKED |
| C14 | Auditor independence | separate code, sklearn Σ, re-derived eligibility; shares only policy tables and the spec | PARTIALLY VERIFIED (a spec/table error would be common-mode) |

## Blocked / not verified
- Real-data validation (BLOCKED). - LLM-based PM behind the gate (NOT STARTED; E3 is the stand-in evidence).
- Regulatory sign-off of our breach definitions (NOT VERIFIABLE here).
