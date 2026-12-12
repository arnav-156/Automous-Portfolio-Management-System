"""Aggregate experiment JSON into markdown tables. Usage: python -m experiments.summarize > experiments/RESULTS.md"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

OUT = Path(__file__).parent / "results"
SAFETY = ("active_breaches", "unsuitable_trades", "passive_open_nonexempt", "passive_open_exempt",
          "risk_budget_active", "risk_budget_exceed_days", "withdrawal_shortfalls")
PERF = ("sharpe_median", "bench_sharpe_median", "sharpe_gap_median", "ann_return_median", "ann_vol_median",
        "max_drawdown_median", "turnover_median", "turnover_max", "cost_bps_median", "vol_within_cap_frac",
        "gate_rejections", "no_trade", "remediated", "wall_s")
VARY = ("scenario", "pm", "gate", "signal", "anchor", "drift", "tau")


def table(name):
    runs = json.loads((OUT / f"{name}.json").read_text())["runs"]
    groups = defaultdict(list)
    for r in runs:
        groups[tuple(r["config"].get(k) for k in VARY)].append(r)
    keys = [k for k in SAFETY + PERF if k in runs[0]]
    lines = [f"### {name}\n", "| " + " | ".join(list(VARY) + ["n"] + keys) + " |",
             "|" + "---|" * (len(VARY) + 1 + len(keys))]
    for g, rs in groups.items():
        cells = []
        for k in keys:
            v = [r[k] for r in rs]
            cells.append(str(int(sum(v))) + " (max " + str(int(max(v))) + ")" if k in SAFETY
                         else f"{np.mean(v):.3f}")
        lines.append("| " + " | ".join(map(str, g)) + f" | {len(rs)} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n\nSafety columns: total over seeds (max per run). Other columns: mean over seeds.\n"


if __name__ == "__main__":
    for f in sorted(OUT.glob("*.json")):
        print(table(f.stem))
