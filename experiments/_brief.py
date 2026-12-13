"""Compact one-line-per-config view of phase-2 tables (used to write the report)."""
import sys
from experiments.summarize_phase2 import table

C = [("act", "active_breaches"), ("uns", "unsuitable_trades"), ("appr", "approval_discrepancies"),
     ("str", "fill_structure_violations"), ("capv", "cost_cap_violations"), ("unres", "unresolved_after_window"),
     ("eodNX", "eod_awaiting_nonexempt"), ("nxMax", "nonexempt_episode_max_days"),
     ("exD", "eod_awaiting_exempt"), ("exOpen", "passive_open_exempt"), ("exMax", "exempt_episode_max_days"),
     ("volX", "risk_budget_exceed_days"), ("wsf", "withdrawal_shortfalls"), ("rej", "gate_rejections"),
     ("part", "exec_partial"), ("unf", "exec_unfilled"), ("ndg", "prefix_nudge_exempt"), ("gap", "sharpe_gap_median"),
     ("TE", "tracking_error_median"), ("TO", "turnover_median"), ("TOmax", "turnover_max"), ("cost", "cost_bps_median"),
     ("vol", "ann_vol_median"), ("mdd", "max_drawdown_median"), ("cvar", "cvar95_daily_median"),
     ("tax", "est_tax_bp_median"), ("wash", "wash_sales"), ("lotd", "lot_reconciliation_max_abs_diff"),
     ("divd", "dividend_reconciliation_max_abs_diff"), ("recon", "reconciliation_max_abs_diff"), ("s", "wall_s")]
for n in sys.argv[1:]:
    print("##", n)
    for r in table(n):
        tag = (f"{r['scenario']}{'+wave' if r['wave'] else ''} {r['execution']}/{r['costs']}/ff{r['fill_fail']}"
               f"/pre{int(r['prefix_safe'])}/ord{int(bool(r['prefix_order']))}/ndg{int(bool(r['prefix_nudge']))}"
               f"/rs{r['resubmit']}/liq{int(r['restricted_liquidation'])}/{r['lots']}/dq={r['dq']} n={r['n']}")
        vals = " ".join(f"{a}={round(r[k], 4) if isinstance(r.get(k), float) else r.get(k)}" for a, k in C if k in r)
        print(tag, "|", vals)
