# Success Criteria

## Primary (from the user's statement — non-negotiable)
| # | Criterion | Target | Measured by |
|---|---|---|---|
| P1 | Active breaches | 0 on every seed/scenario | independent AuditAgent replay |
| P2 | Unsuitable trades | 0 on every seed/scenario | AuditAgent |
| P3 | Non-exempt passive breaches open at EOD | 0 | AuditAgent EOD state check |
| P4 | Accounts × horizon | 50 accounts × 504 trading days, daily cycle | run log |

## Secondary (derived)
| # | Criterion | Target | Basis |
|---|---|---|---|
| S1 | Gate soundness under adversarial proposer | 0 breaches with random/adversarial PM | shielding claim must hold for *any* proposer |
| S2 | Reproducibility | identical ledger hash for identical seed | research discipline |
| S3 | No look-ahead | decisions up to day t unchanged when prices after t are altered | backtest validity |
| S4 | Mandate-consistent risk | realised vol ≤ risk cap for ≥ 90% of accounts | mandate is the client's risk budget; 10% slack for estimation error of a 2-year realised vol |
| S5 | Turnover | annual turnover ≤ 150% for all accounts (enforced) | anti-churning |
| S6 | Performance not destroyed by compliance | median Sharpe within 0.15 of the static policy benchmark (same risk band, monthly rebalanced, no compliance logic) | compliance should cost little; threshold is a judgment, stated up front |
| S7 | Runtime | full 50×504 run < 10 min on a laptop | iteration speed |

## Failure conditions
Any P1–P3 > 0 on any evaluated seed ⇒ project FAILED for that claim, regardless of other results.
Blocked items (e.g. real-data validation) reported as BLOCKED, never as passed.

## Baselines
B0 static policy portfolio per risk band (benchmark), B1 constraint-aware PM without gate, B2 naive PM + gate.
