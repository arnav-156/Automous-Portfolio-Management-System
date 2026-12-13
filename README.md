# Autonomous Portfolio Management System (APMS)

A shielded multi-agent system that manages **50 client accounts daily over a simulated two-year horizon
(504 trading days)** with a verifiable **zero-breach / zero-unsuitable-trade** property.

Core idea: safety is not delegated to the decision-maker. Any portfolio-manager agent (optimiser, heuristic, LLM,
RL, or a deliberately adversarial one) can only *propose* trades. A small deterministic **ComplianceAgent** checks
every batch against the client's compiled mandate at both cost extremes and approves it only if no rule is created
or worsened; the **ExecutionAgent** refuses anything without a single-use approval bound to that exact batch; an
**AuditAgent** written independently replays the whole ledger afterwards.

```
MarketData ─► RiskModel (Ledoit-Wolf Σ) ─► Research (BL prior + shrunk momentum μ)
KYC (profiles, life events) ─► Mandate ─► Monitor (daily triggers) ─► PortfolioManager (SLSQP)
   ─► ComplianceAgent gate ─(repair: drop / α-bisection / RemediationAgent)─► ExecutionAgent ─► Ledger ─► AuditAgent
```

## Quick start
```
pip install numpy scipy scikit-learn pytest hypothesis
python run.py --seed 0                 # 50 accounts x 504 days + independent audit + metrics
python -m pytest tests -q              # unit, integration, mutation and property tests
python -m experiments.run_experiments  # all experiments (results in experiments/results/)
```

## Layout
| Path | Content |
|---|---|
| `apms/` | agents: `market`, `clients` (KYC/mandates), `risk`, `portfolio` (PM + remediation), `compliance` (gate), `execution`, `orchestrator` (daily loop + monitor), `audit` (independent), `metrics` |
| `tests/` | property tests (Hypothesis) for gate soundness, system/mutation tests |
| `experiments/` | experiment runner and JSON results |
| `research/`, `planning/`, `verification/`, `project_memory/` | research, plans, verification evidence, persistent project state |

See `FINAL_REPORT.md` for results and the honest status of every requirement.

## Phase 2 (experimental options, all default OFF; `Config()` = phase 1)
- Execution realism:
  - next-open execution with a gate re-check;
  - square-root impact, venue failures and partial fills;
  - a **prefix certificate**, so every partially executed batch is still safe.
- Independent reference policy (`apms/policy_ref.py`) used by the auditor.
- Corporate actions; tax lots (FIFO / HIFO / tax-optimised).
- Data validator with quarantine.
- An optional restricted-list liquidation.
- Report: `PHASE2_REPORT.md`. Experiments: `experiments/NEXT_PHASE_EXPERIMENT_REPORT.md`. Verification: `verification/NEXT_PHASE_VERIFICATION_REPORT.md`.

```
python run.py --seed 0 --execution next_open --costs impact --fill-fail 0.01 --prefix-order --prefix-nudge --resubmit 5 --lots hifo   # = SEL
python -m experiments.run_phase2 X1_execution            # results in experiments/results/phase2/
python -m experiments._brief X1_execution                # compact table
python -m verification.mutation_suite                    # deliberate-defect suite
```
