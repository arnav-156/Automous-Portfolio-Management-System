# Risk Register

| id | Risk | Likelihood | Impact | Mitigation | Status |
|---|---|---|---|---|---|
| K1 | Gate logic bug lets a breach through | M | Critical | property tests, independent auditor, adversarial PM experiment | open |
| K2 | Auditor shares a bug with the gate | M | High | auditor written separately, different Σ implementation (sklearn), different data layout | open |
| K3 | Vol cap infeasible with asset-class minimums in stress | H | Medium | min-vol fallback; exceedance classified & reported, not hidden | open |
| K4 | Look-ahead bias inflates performance | M | High | risk model/research use returns ≤ t; perturbation test | open |
| K5 | Synthetic market unrepresentative | H | Medium | regime switching, fat tails, jumps, crash event, stress scenario; real-data validation BLOCKED (offline) | accepted |
| K6 | Churning from frequent rebalances | M | Medium | drift threshold, turnover cap, min trade size | open |
| K7 | SLSQP failure/NaN | M | Low | fallback chain; gate rejects bad proposals | open |
| K8 | Overfitting hyperparameters to dev seeds | M | Medium | held-out evaluation seeds | open |
| K9 | Frozen positions (halt/restricted) make cure impossible | H | Low | explicit exemption class; cured when tradeable; reported | open |
