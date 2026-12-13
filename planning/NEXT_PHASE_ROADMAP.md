# Next-Phase Roadmap (Phase 2)

## Objective
Make the phase-1 safety claims survive realistic execution, data and accounting conditions, with verification that does not share policy tables with the engine. Returns are not an objective. Phase-1 guarantees must not regress.

## Workstream scoring

Scale is 1–5, higher is better. "Break risk" is scored inverted: 5 means low risk of breaking established guarantees.

| WS | Workstream | Safety impact | Research value | Realism | Feasibility | Effort (5 = small) | Deps | Break risk (5 = low) | Indep. validation | Total | Decision |
|---|---|---|---|---|---|---|---|---|---|---|---|
| WS6 | Independent policy spec + differential tests | 5 | 3 | 2 | 5 | 5 | none | 5 | 5 | **35** | DO first (removes common mode before anything else changes) |
| WS2+3 | Next-open execution + spread/impact + partial fills | 5 | 5 | 5 | 4 | 2 | WS6 (auditor must judge new fills) | 2 | 4 | **32** | DO; gate invariant analysed first (ARCH §3) |
| WS5 | Restricted liquidation (policy flag) | 3 | 3 | 3 | 5 | 5 | WS6 | 4 | 4 | **30** | DO as option, default OFF |
| WS7 | Scale / longer horizon / stress | 3 | 3 | 3 | 5 | 4 | WS2 | 5 | 4 | **30** | DO (stress scenarios + runtime) |
| WS4 | Tax lots + wash-sale accounting | 2 | 3 | 4 | 4 | 3 | WS1-CA (splits adjust lots) | 3 | 5 | **27** | DO lot accounting; DEFER tax-aware optimiser |
| WS1 | Real data | 4 | 5 | 5 | 1 (blocked) | 3 | licence/permission | 4 | 3 | — | BLOCKED; do provider + validator + corporate actions offline |
| WS8 | LLM/RL proposer | 1 | 4 | 2 | 3 | 2 | none | 4 | 3 | 19 | DEFER: E3 already shows safety is proposer-independent |

## Sequence (dependency-ordered)
M0 baseline, then M1 (WS6), then M2 (engine restructure: step/checkpoint, per-account RNG), then M3 (WS2+3), then M4 (WS5). M5 (WS1-offline: CAs, provider, validator) and M6 (WS4 lots) come next. M7 (WS7 stress/scale) follows, then M8 (verification suite), then M9 (held-out evaluation + reports).

## Milestones, tasks, acceptance criteria

| ID | Task | Acceptance criterion | Independent test |
|---|---|---|---|
| **M0** | | | |
| T0.1 | Reproduce phase-1 tests + seed-0 hash | 19 pass; hash `4dc1450f…` | logs in `experiments/results/phase2/` |
| **M1 WS6** | | | |
| T1.1 | `apms/policy_ref.py`: reference policy spec written independently (declarative rows, derived product attributes) | importable; no import of `universe` policy tables | grep test: `policy_ref.py` and `audit.py` never reference `U.RISK_BANDS` etc. |
| T1.2 | Auditor uses only `policy_ref` (plus ticker identity and market data) | E7 seed results unchanged (definitions equal) | re-run seed 0 audit |
| T1.3 | Differential test: engine `measures`/`allowed` vs reference on random states | 0 mismatches in ≥ 2,000 cases | Hypothesis |
| T1.4 | Table-mutation detection | every single-entry mutation of 8 engine tables is detected by T1.3 or by the auditor | mutation suite |
| **M2 Engine** | | | |
| T2.1 | Restructure `run()` into `Engine.step(t)`; pickle checkpoint/restore | legacy mode hash identical to `4dc1450f…` | test_checkpoint_restore |
| T2.2 | Per-account execution RNG in new modes | subset-of-book run reproduces per-account fills | metamorphic test |
| **M3 WS2+3** | | | |
| T3.1 | Open prices in `Market` from an independent RNG (closes unchanged); overnight gap θ; jumps after halts fully overnight | closes identical to phase 1 | test |
| T3.2 | Next-open timeline: decide at close t, release at open t+1, gate re-check at open marks, withdrawals paid after the open | no-look-ahead test passes in next-open mode | perturbation test |
| T3.3 | Cost model: half-spread + Y·σ·√(q/ADV); marketable limit at mark·(1 ± cap); any excess is unfilled | every fill cost ≤ cap | auditor check + property test |
| T3.4 | Venue partial fills / rejections (random) | — | — |
| T3.5 | Prefix-safe gate check + cancel-on-partial in execution; sells-first ordering, buys-first fallback | Hypothesis: approved ⇒ safe for every prefix + partial-fill fraction at both cost extremes (auditor code) | property test; ablation X1c must show breaches |
| T3.6 | Approval log; auditor verifies log hash, state fingerprint vs own replay, single use, fill structure | 0 approval discrepancies; mutations (replay, forged, tampered fill) detected | mutation suite |
| T3.7 | Auditor: open-phase pre/post at open marks; "unresolved after execution window" metric; breach episodes and durations | — | — |
| **M4 WS5** | | | |
| T4.1 | `restricted_liquidation` flag: firm-restricted sells allowed only in cure mode, only for scope violations that include the security | gate + auditor + property test agree | property test with flag |
| T4.2 | Experiment X2: exempt breach-days with flag off vs on | report both; default stays OFF pending compliance sign-off | auditor |
| **M5 WS1-offline** | | | |
| T5.1 | Corporate actions (dividends, splits) in market (`corp_actions` scenario flag); engine + auditor apply them independently | buy-and-hold wealth identical to total-return path | metamorphic test |
| T5.2 | `apms/data.py`: CSV provider + validator (reject / quarantine / ffill) | round-trip hash equality; injected-defect detection ≥ 99% for spikes/NaN/non-positive/stale ≥ 5 days | unit tests |
| **M6 WS4** | | | |
| T6.1 | Tax lots (FIFO/HIFO/TAXOPT), realised ST/LT gains, lot-level loss-sale day; wash sales that occur are recorded with basis carry | auditor's independent lot replay matches the engine to 1e-6 | test + mutation |
| T6.2 | Experiment X3: lot methods vs realised gains and tax drag | report | — |
| **M7 WS7** | | | |
| T7.1 | Scenarios: bear, gap, illiquid (time-varying ADV), withdrawal_wave, failures, compound | all run; safety metrics reported | auditor |
| T7.2 | Runtime/memory at 50 and 250 accounts | measured | — |
| **M8 verification** | | | |
| T8.1 | Mutation suite (≥ 10 defects) | every defect detected | script output |
| T8.2 | Stateful approval machine (Hypothesis) | passes; non-vacuous | — |
| **M9** | | | |
| T9.1 | Held-out evaluation of the selected phase-2 config on seeds 100–109 / 200–209 plus stress scenarios on 300–304 | 0 active, 0 unsuitable, 0 approval discrepancies; unresolved-after-window reported | auditor |
| T9.2 | Reports, claim register, memory | all required files | — |

## Risks and fallbacks

| Risk | Fallback |
|---|---|
| Prefix-safety makes swap batches infeasible and floors stay open | buys-first ordering; α-bisection; remediation at the open; report unresolved count honestly |
| Next-open breaks the phase-1 EOD metric | keep legacy close mode as default for phase-1 reproduction; report both metrics |
| Restructure changes legacy hash | stop, diff, fix before continuing (hash is the regression oracle) |
| Reference spec disagrees with engine | investigate which one is wrong against PROBLEM_SPECIFICATION; record in KNOWN_FAILURES |

## Explicitly deferred
- WS8: LLM/RL proposer.
- Tax-aware optimisation objective.
- Real data (BLOCKED).
- Intraday execution schedules (VWAP/TWAP).
- Multi-jurisdiction tax.
- Security-master versioning.
- Distributed or concurrent operation.
