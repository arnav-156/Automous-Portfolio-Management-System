# Final Report — Autonomous Portfolio Management System

**Problem.** Engineer a multi-agent system that manages 50 distinct client accounts continuously over a simulated
two-year horizon with zero compliance breaches and zero unsuitable trades.

**Answer in one line.** A *shielded* multi-agent pipeline — the decision-makers only propose; one small deterministic
compliance gate disposes; execution refuses anything not approved for that exact batch and account state; an
independently written auditor replays everything — achieved 0 active breaches, 0 unsuitable trades and 0 open
non-exempt passive breaches on 504,000 held-out account-days (base + stress), and kept that safety even against a
deliberately adversarial portfolio manager. All results are from a synthetic market.

## A. Research
Investigated LLM trading agents (TradingAgents, FinMem/FinAgent/FinCon, InvestorBench, risk-first audits), suitability
regulation (FINRA 2111 / Reg BI, MiFID II, wash-sale), buy-side compliance practice (pre-trade hard blocks, active vs
passive breaches, cure windows), portfolio construction under estimation error (Markowitz, DeMiguel 1/N, Ledoit-Wolf,
Black-Litterman), and safe-RL shielding/action projection. Key influence: safety belongs in the execution path
(shielding + OMS practice). Gap: no public benchmark or method for multi-account suitability-constrained autonomy with
a verifiable zero-breach property. Details: `research/RESEARCH_REPORT.md`.

## B. Architecture
Final: candidate D (`research/ARCHITECTURE_CANDIDATES.md`, `planning/SYSTEM_ARCHITECTURE.md`).
Agents: MarketData, RiskModel (Ledoit-Wolf), Research (BL prior/momentum — not used in selected config), KYC
(profiles → mandates, life events), Monitor, PortfolioManager (SLSQP, policy-anchored, ADV/wash aware), Compliance
(gate), Remediation (greedy whole-share cure), Execution, Audit. Deterministic orchestrator, seeded, single process.

Two results make the design defensible:
1. **Slippage soundness** — with positions marked at close, every violation measure is monotone in total fill cost,
   so checking the zero-cost and max-cost extremes covers every possible fill (derivation §5; property-tested).
2. **Convex repair** — violation measures are convex in weights, so scaling a rejected batch toward current holdings
   never worsens a violation (modulo integer rounding/costs, which the gate re-checks).

Rejected: monolithic optimiser (E1 breaches), rule-based robo (cannot express the event logic; kept as benchmark and
as the policy anchor), LLM multi-agent (non-deterministic, costly, no safety evidence). `experiments/ARCHITECTURE_SELECTION_REPORT.md`.

## C. Development
Files: `apms/universe.py` (instruments + policy tables), `market.py`, `clients.py`, `risk.py`, `portfolio.py`,
`compliance.py`, `execution.py`, `orchestrator.py`, `audit.py`, `metrics.py`; `run.py`; `tests/`; `experiments/`.
No new dependencies beyond numpy/scipy/scikit-learn (sklearn used only by the auditor for independence) and
pytest/hypothesis for tests. Design decisions D1–D15 in `planning/DECISION_LOG.md`.

## D. Experiments (dev seeds 0–4; held-out 100–109 and stress 200–209)
| | Result |
|---|---|
| E1 gate removed | best PM still produced 1 active breach + 1 open breach; first-gen PM 32 breaches + 1,118 churning trades |
| E2 naive PM + gate | safety 0/0; liveness poor (668 open breach-days), 10× runtime |
| E3 adversarial PM + gate | 125,941 proposals (half random garbage) → 0 active / 0 unsuitable |
| E4 signals | momentum hurts (−0.28 Sharpe, 1.37 turnover); policy anchor + no signal best (+0.002, 0.21) |
| E6 drift × τ | drift irrelevant; τ 0.05 |
| E7 held-out (504k account-days) | **0 / 0 / 0**; Sharpe gap +0.001 base, +0.008 stress; turnover ≤ 0.55; vol within cap 100% |
Failed approaches and their lessons (14 items) are preserved in `project_memory/KNOWN_FAILURES.md`. Every one was a
liveness failure from rule *interactions*; none was a safety failure once the gate existed.

## E. Verification
19 tests pass, incl. a 3,000-example Hypothesis property test of gate soundness judged by auditor code at zero, max and
random slippage; LW vs sklearn equivalence; reproducibility (ledger hash); no-look-ahead perturbation; execution
bypass/tamper/replay; auditor mutation test. Independent auditor on every experiment run (reconciliation error
≤ 5e-10). Claim register: `verification/VERIFICATION_REPORT.md`. Critique: `verification/ADVERSARIAL_REVIEW.md`.

## F. Critical assessment
- **Synthetic market only.** Regime-switching, fat-tailed, with halts, a fraud crash and restricted lists — but not
  real data. Real-data validation is BLOCKED (offline).
- **Definitions are ours.** "Zero breaches" means: zero *active* breaches, zero trades failing trade-level rules, and
  zero *curable* passive breaches left open at end of day. Positions that cannot legally be traded (halted / on a
  restricted list) are reported as *exempt* (537 of 504,000 account-days in E7). A stricter definition that forbids
  any end-of-day breach regardless of tradability would **fail**.
- **Same-bar execution** (decide and fill at the same close, with bounded slippage) flatters performance slightly;
  safety unaffected because the gate checks at the execution snapshot. Slippage is assumed bounded; if real fills
  can exceed the bound the soundness proof does not cover them.
- **No alpha.** Performance equals the policy benchmark. That is the honest result in a market with no built-in
  predictability.
- **Common-mode risk.** Gate and auditor share the policy tables and the written spec.

## G. Final status
| Requirement | Status |
|---|---|
| R1 multi-agent system, 50 distinct accounts | COMPLETE |
| R2 continuous daily management, 504 trading days | COMPLETE |
| R3 zero compliance breaches | COMPLETE in simulation under the stated definitions (independently audited, held-out + stress); strict "no EOD breach even when untradeable" reading: FAILED (537 exempt breach-days) |
| R4 zero unsuitable trades | COMPLETE in simulation (independently audited) |
| R5 simulated environment | COMPLETE |
| Safety independent of decision-maker | COMPLETE (E3, property tests) |
| Real-market validation | BLOCKED |
| LLM/RL PM behind the gate | NOT STARTED |

## H. Next roadmap
See `project_memory/NEXT_ACTIONS.md`: real data → restricted-list liquidation exception (removes exempt breaches) →
next-open execution → tax lots → LLM/RL PM behind the gate → independent second policy table → scale test.
