# Development Roadmap

| Stage | Objective | Deliverables | Test / acceptance | Risk | Rollback |
|---|---|---|---|---|---|
| 1 | Environment | universe.py, market.py, clients.py | deterministic for seed; stats sane (equity vol ~16%, bonds ~5%) | unrealistic sim | params isolated in one place |
| 2 | Risk & research | risk.py | LW matches sklearn LW within 1e-8; no look-ahead test | look-ahead | — |
| 3 | Compliance core | compliance.py | unit + property tests: gate-approved ⇒ no new/worse violation at any fill | gate bug = project failure | gate is pure functions |
| 4 | Execution & ledger | execution.py | refuses unapproved/tampered batch; fills within slip bounds | — | — |
| 5 | PM agent | portfolio.py | optimiser returns feasible targets in tests; fallback on failure | solver infeasibility | fallback chain |
| 6 | Orchestrator + monitor | orchestrator.py, run.py | 50×504 run completes < 10 min | runtime | trigger thresholds |
| 7 | Independent auditor | audit.py | detects injected breaches (mutation test) | shared bugs | separate code path, sklearn Σ |
| 8 | Experiments | experiments/ | E1–E8 results + selection report | overfitting to dev seeds | held-out seeds |
| 9 | Verification & adversarial review | verification/ | reports | — | — |

Dependencies: 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 (3 and 7 deliberately written separately).
Order rationale: the gate (3) is the highest-risk component and is built and tested before anything that uses it.
