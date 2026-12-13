"""Phase-2 experiments. Usage: python -m experiments.run_phase2 X1 X2 ... (default: all except X7/X6).

Dev seeds 0-4 for design choices; fresh seeds 300-304 for stress scenarios; held-out 100-109 / 200-209 only in X7
(the same seeds as phase-1 E7, for a before/after comparison). Results: experiments/results/phase2/<EXP>.json.
Phase-1 result files are never overwritten.
"""
import dataclasses
import json
import platform
import sys
import time
import tracemalloc
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from apms.audit import audit
from apms.data import clean, inject_defects
from apms.market import simulate
from apms.metrics import summarize
from apms.orchestrator import Config, run

OUT = Path(__file__).parent / "results" / "phase2"
DEV = range(5)
LEGACY = dict(anchor=True, signal="zero", drift=0.04, tau=0.05)                 # phase-1 selected (E7)
P2_STRICT = dict(LEGACY, execution="next_open", costs="impact", fill_fail=0.01)  # v1 candidate: liveness failure (F17)
P2 = dict(P2_STRICT, prefix_order=True, prefix_nudge=True)                       # phase-2 candidate (X1f)
SEL = dict(P2, resubmit=5, lots="hifo")                                         # selected on dev seeds: X1R (resubmit), X3 (lots)

EXPERIMENTS = {
    "X0_legacy_reaudit": [dict(seed=s, **LEGACY) for s in range(100, 110)]
                         + [dict(seed=s, scenario="stress", **LEGACY) for s in range(200, 210)],
    "X1_execution": [dict(seed=s, **kw) for s in DEV for kw in (
        dict(LEGACY),                                                            # a: close, uniform (phase 1)
        dict(LEGACY, execution="next_open"),                                     # b: timing only (no partial fills)
        dict(LEGACY, execution="next_open", costs="impact"),                     # c: + impact behind the limit cap
        dict(P2_STRICT),                                                         # d: + 1% venue partials (v1)
        dict(P2_STRICT, prefix_order=True),                                      # e: + greedy prefix-safe planner
        dict(P2),                                                                # f: + D27 nudge exemption (proposed)
        dict(P2, prefix_safe=False),                                             # g: ablation: no prefix cert/cancel
        dict(P2, resubmit=0),                                                    # h: ablation: no remainder resubmit
        dict(P2, fill_fail=0.05))],                                              # i: 5x venue failure rate
    "X1R_resubmit": [dict(P2, seed=s, fill_fail=ff, resubmit=5) for s in DEV for ff in (0.01, 0.05)],
    "X2_restricted": [dict(seed=s, restricted_liquidation=r, **P2) for s in DEV for r in (False, True)],
    "X3_lots": [dict(P2, seed=s, lots=m) for s in DEV for m in ("avg", "fifo", "hifo", "taxopt")],
    "X4_stress": [dict(SEL, seed=s, scenario=sc, **extra) for s in range(300, 305) for sc, extra in (
        ("base", dict(wave=True)), ("bear", {}), ("gap", {}), ("illiquid", {}), ("ca", {}),
        ("compound", dict(wave=True, fill_fail=0.05)))],
    "X5_data_quality": [dict(SEL, seed=s, dq=p) for s in DEV for p in ("clean", "ffill", "quarantine")],
    "X6_scale": [dict(SEL, seed=400, n_accounts=250), dict(SEL, seed=401, days=1260)],
    "X7_heldout": [dict(SEL, seed=s) for s in range(100, 110)] + [dict(SEL, seed=s, scenario="stress") for s in range(200, 210)]
                  + [dict(SEL, seed=s, restricted_liquidation=True) for s in range(100, 110)]
                  + [dict(SEL, seed=s, scenario="stress", restricted_liquidation=True) for s in range(200, 210)],
}


def job(kw):
    kw = dict(kw)
    dq = kw.pop("dq", None)
    t0 = time.perf_counter()
    tracemalloc.start()
    cfg = Config(**kw)
    truth = None
    if dq:
        truth = simulate(cfg.seed, cfg.days, cfg.scenario)
        seen = truth if dq == "clean" else clean(inject_defects(truth, cfg.seed)[0], dq)[0]
        res = run(cfg, market=seen)
        res = dataclasses.replace(res, market=truth)              # judge decisions made on bad data against truth
    else:
        res = run(cfg)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    rep = audit(res)
    out = summarize(res, rep)
    out.update(config=dict(asdict(cfg), dq=dq), ledger_hash=res.ledger_hash(), wall_s=time.perf_counter() - t0,
               peak_mem_mb=peak / 2 ** 20,
               exempt_episode_list=[list(e) for e in rep.exempt_episodes],
               unresolved_list=[list(x) for x in rep.unresolved_after_window[:50]])
    return out


def main(names):
    OUT.mkdir(parents=True, exist_ok=True)
    import scipy
    import sklearn
    env = dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
               sklearn=sklearn.__version__, platform=platform.platform())
    for name in names:
        t0 = time.perf_counter()
        with Pool(min(12, len(EXPERIMENTS[name]))) as pool:
            rows = pool.map(job, EXPERIMENTS[name], chunksize=1)
        (OUT / f"{name}.json").write_text(json.dumps(dict(env=env, runs=rows), indent=1, default=float), encoding="utf-8")
        print(f"{name}: {len(rows)} runs in {time.perf_counter() - t0:.0f}s", flush=True)
        for r in rows:
            c = r["config"]
            print(f"  seed={c['seed']:>3} {c['scenario']:8} ex={c['execution']:9} costs={c['costs']:7} ff={c['fill_fail']:.2f} "
                  f"pre={c['prefix_safe']!s:5} ord={c['prefix_order']!s:5} ndg={c['prefix_nudge']!s:5} rs={c['resubmit']} liq={c['restricted_liquidation']!s:5} lots={c['lots']:6} "
                  f"dq={c['dq']} | act={r['active_breaches']} uns={r['unsuitable_trades']} appr={r['approval_discrepancies']} "
                  f"struct={r['fill_structure_violations']} capv={r['cost_cap_violations']} "
                  f"open_nx={r['passive_open_nonexempt']} unres={r['unresolved_after_window']} eodNX={r['eod_awaiting_nonexempt']} "
                  f"exempt={r['passive_open_exempt'] + r['eod_awaiting_exempt']} epis={r['exempt_episodes']} "
                  f"nxMax={r['nonexempt_episode_max_days']} volX={r['risk_budget_exceed_days']} | "
                  f"gap={r['sharpe_gap_median']:+.3f} TE={r['tracking_error_median']:.4f} TO={r['turnover_median']:.2f}/"
                  f"{r['turnover_max']:.2f} cost={r['cost_bps_median']:.1f}bp rej={r['gate_rejections']} "
                  f"noTr={r['no_trade']} part={r['exec_partial']}+{r['exec_unfilled']} t={r['wall_s']:.0f}s "
                  f"mem={r['peak_mem_mb']:.0f}MB", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or [k for k in EXPERIMENTS if k not in ("X6_scale", "X7_heldout")])
