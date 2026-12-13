"""Aggregate phase-2 result files into tables. Usage: python -m experiments.summarize_phase2 X1_execution ..."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "results" / "phase2"
KEYS = ("execution", "costs", "fill_fail", "prefix_safe", "prefix_order", "prefix_nudge", "resubmit", "restricted_liquidation", "lots", "scenario",
        "wave", "dq")
SUM = ("active_breaches", "unsuitable_trades", "approval_discrepancies", "fill_structure_violations",
       "cost_cap_violations", "passive_open_nonexempt", "unresolved_after_window", "eod_awaiting_nonexempt",
       "passive_open_exempt", "eod_awaiting_exempt", "exempt_episodes", "risk_budget_exceed_days", "gate_rejections",
       "exec_partial", "exec_unfilled", "withdrawal_shortfalls", "prefix_nudge_exempt")
MEAN = ("sharpe_gap_median", "tracking_error_median", "turnover_median", "cost_bps_median", "ann_vol_median",
        "max_drawdown_median", "cvar95_daily_median", "buyhold_sharpe_median", "one_over_n_sharpe_median",
        "sharpe_median", "est_tax_bp_median", "realized_st_bp_median", "realized_lt_bp_median", "wall_s", "peak_mem_mb")
MAX = ("nonexempt_episode_max_days", "exempt_episode_max_days", "turnover_max", "lot_reconciliation_max_abs_diff",
       "dividend_reconciliation_max_abs_diff", "reconciliation_max_abs_diff")


def table(name):
    runs = json.load(open(OUT / f"{name}.json", encoding="utf-8"))["runs"]
    g = defaultdict(list)
    for r in runs:
        g[tuple(r["config"].get(k) for k in KEYS)].append(r)
    rows = []
    for key, rs in g.items():
        row = dict(zip(KEYS, key), n=len(rs), seeds=sorted(r["config"]["seed"] for r in rs))
        row.update({k: int(sum(r.get(k, 0) or 0 for r in rs)) for k in SUM})
        row.update({k: float(np.mean([r[k] for r in rs if r.get(k) is not None])) for k in MEAN if any(k in r for r in rs)})
        row.update({k: float(max(r.get(k, 0) or 0 for r in rs)) for k in MAX})
        row["wash_sales"] = int(sum(r.get("wash_sales", 0) for r in rs))
        rows.append(row)
    return rows


if __name__ == "__main__":
    for n in sys.argv[1:]:
        print("##", n)
        for row in table(n):
            print(json.dumps(row, default=float))
