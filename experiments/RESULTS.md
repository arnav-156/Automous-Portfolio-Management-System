### E1_no_gate

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | aware | False | zero | True | 0.04 | 0.05 | 5 | 1 (max 1) | 0 (max 0) | 1 (max 1) | 227 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.230 | -0.226 | 0.002 | 0.004 | 0.086 | 0.152 | 0.214 | 0.424 | 5.024 | 1.000 | 0.000 | 0.000 | 0.000 | 15.881 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

### E2_naive_pm

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | naive | True | zero | True | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 668 (max 398) | 240 (max 131) | 0 (max 0) | 125 (max 50) | 0 (max 0) | -0.237 | -0.226 | -0.005 | 0.010 | 0.064 | 0.108 | 0.462 | 0.613 | 6.326 | 1.000 | 208430.200 | 12740.200 | 6805.000 | 337.373 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

### E3_adversarial_pm

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | adversarial | True | zero | True | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 1447 (max 956) | 413 (max 175) | 0 (max 0) | 375 (max 130) | 0 (max 0) | -0.258 | -0.226 | -0.015 | 0.001 | 0.087 | 0.155 | 1.142 | 1.683 | 15.328 | 1.000 | 100375.400 | 10836.200 | 704.000 | 130.108 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

### E4_signal

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | aware | True | zero | False | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 20 (max 20) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.312 | -0.226 | -0.036 | 0.012 | 0.054 | 0.089 | 0.393 | 0.556 | 6.477 | 1.000 | 0.000 | 0.000 | 0.000 | 38.683 |
| base | aware | True | prior | False | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 195 (max 107) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.297 | -0.226 | -0.045 | 0.009 | 0.061 | 0.103 | 0.458 | 0.805 | 7.427 | 1.000 | 1.800 | 0.200 | 0.000 | 34.818 |
| base | aware | True | prior_mom | False | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 157 (max 107) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.506 | -0.226 | -0.275 | -0.007 | 0.068 | 0.123 | 1.371 | 1.747 | 18.959 | 1.000 | 13425.200 | 927.400 | 0.200 | 77.925 |
| base | aware | True | zero | True | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 227 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.230 | -0.226 | 0.002 | 0.004 | 0.086 | 0.152 | 0.214 | 0.424 | 5.028 | 1.000 | 0.200 | 0.000 | 0.000 | 31.758 |
| base | aware | True | prior | True | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 314 (max 139) | 0 (max 0) | 1 (max 1) | 0 (max 0) | -0.228 | -0.226 | 0.016 | -0.004 | 0.111 | 0.198 | 0.461 | 0.758 | 7.826 | 0.940 | 0.800 | 0.000 | 0.000 | 38.096 |
| base | aware | True | prior_mom | True | 0.04 | 0.05 | 5 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 204 (max 116) | 0 (max 0) | 439 (max 439) | 0 (max 0) | -0.353 | -0.226 | -0.109 | -0.014 | 0.112 | 0.204 | 0.940 | 1.305 | 13.428 | 0.976 | 4952.800 | 447.000 | 0.000 | 41.911 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

### E6_drift_tau

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | aware | True | zero | True | 0.02 | 0.05 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 189 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.458 | -0.447 | -0.001 | -0.018 | 0.086 | 0.172 | 0.218 | 0.427 | 5.174 | 1.000 | 0.333 | 0.000 | 0.000 | 31.059 |
| base | aware | True | zero | True | 0.02 | 0.2 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.496 | -0.447 | -0.043 | -0.021 | 0.085 | 0.173 | 0.241 | 0.436 | 5.728 | 1.000 | 0.000 | 0.000 | 0.000 | 24.559 |
| base | aware | True | zero | True | 0.02 | 1.0 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.628 | -0.447 | -0.147 | -0.026 | 0.081 | 0.175 | 0.166 | 0.397 | 4.882 | 1.000 | 0.333 | 0.000 | 0.000 | 22.007 |
| base | aware | True | zero | True | 0.04 | 0.05 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 189 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.463 | -0.447 | -0.005 | -0.018 | 0.085 | 0.172 | 0.214 | 0.423 | 5.125 | 1.000 | 0.333 | 0.000 | 0.000 | 30.126 |
| base | aware | True | zero | True | 0.04 | 0.2 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.503 | -0.447 | -0.047 | -0.021 | 0.084 | 0.173 | 0.238 | 0.436 | 5.747 | 1.000 | 0.000 | 0.000 | 0.000 | 27.668 |
| base | aware | True | zero | True | 0.04 | 1.0 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.628 | -0.447 | -0.147 | -0.026 | 0.081 | 0.175 | 0.166 | 0.397 | 4.885 | 1.000 | 0.333 | 0.000 | 0.000 | 24.843 |
| base | aware | True | zero | True | 0.06 | 0.05 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 189 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.463 | -0.447 | -0.005 | -0.018 | 0.085 | 0.172 | 0.214 | 0.423 | 5.125 | 1.000 | 0.333 | 0.000 | 0.000 | 32.222 |
| base | aware | True | zero | True | 0.06 | 0.2 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.503 | -0.447 | -0.047 | -0.021 | 0.084 | 0.173 | 0.238 | 0.436 | 5.747 | 1.000 | 0.000 | 0.000 | 0.000 | 26.175 |
| base | aware | True | zero | True | 0.06 | 1.0 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.628 | -0.447 | -0.147 | -0.026 | 0.081 | 0.175 | 0.166 | 0.397 | 4.885 | 1.000 | 0.333 | 0.000 | 0.000 | 25.034 |
| base | aware | True | zero | True | 0.08 | 0.05 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 189 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.463 | -0.447 | -0.005 | -0.018 | 0.085 | 0.172 | 0.214 | 0.423 | 5.125 | 1.000 | 0.333 | 0.000 | 0.000 | 30.533 |
| base | aware | True | zero | True | 0.08 | 0.2 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.503 | -0.447 | -0.047 | -0.021 | 0.084 | 0.173 | 0.238 | 0.436 | 5.747 | 1.000 | 0.000 | 0.000 | 0.000 | 23.591 |
| base | aware | True | zero | True | 0.08 | 1.0 | 3 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 296 (max 139) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.628 | -0.447 | -0.147 | -0.026 | 0.081 | 0.175 | 0.166 | 0.397 | 4.885 | 1.000 | 0.333 | 0.000 | 0.000 | 20.043 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

### E7_heldout

| scenario | pm | gate | signal | anchor | drift | tau | n | active_breaches | unsuitable_trades | passive_open_nonexempt | passive_open_exempt | risk_budget_active | risk_budget_exceed_days | withdrawal_shortfalls | sharpe_median | bench_sharpe_median | sharpe_gap_median | ann_return_median | ann_vol_median | max_drawdown_median | turnover_median | turnover_max | cost_bps_median | vol_within_cap_frac | gate_rejections | no_trade | remediated | wall_s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| base | aware | True | zero | True | 0.04 | 0.05 | 10 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 281 (max 117) | 0 (max 0) | 0 (max 0) | 0 (max 0) | 0.338 | 0.333 | 0.001 | 0.053 | 0.075 | 0.077 | 0.182 | 0.465 | 4.668 | 1.000 | 0.000 | 0.000 | 0.000 | 47.671 |
| stress | aware | True | zero | True | 0.04 | 0.05 | 10 | 0 (max 0) | 0 (max 0) | 0 (max 0) | 256 (max 98) | 0 (max 0) | 0 (max 0) | 0 (max 0) | -0.587 | -0.595 | 0.008 | -0.038 | 0.107 | 0.209 | 0.226 | 0.453 | 5.213 | 1.000 | 0.000 | 0.000 | 0.000 | 37.068 |

Safety columns: total over seeds (max per run). Other columns: mean over seeds.

