"""Experiment runner. Usage: python -m experiments.run_experiments E1 E2 ... (default: all).

Dev seeds 0-4 are used for design/tuning; held-out seeds 100-109 (base) and 200-209 (stress) only for E7.
Each run: simulate -> independent audit -> metrics. Results: experiments/results/<EXP>.json
"""
import json
import platform
import sys
import time
from dataclasses import asdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import scipy
import sklearn

from apms.audit import audit
from apms.metrics import summarize
from apms.orchestrator import Config, run

OUT = Path(__file__).parent / "results"
DEV = range(5)

# selected configuration (updated from E6 evidence; see ARCHITECTURE_SELECTION_REPORT.md)
BEST = dict(anchor=True, signal="zero", drift=0.04, tau=0.05)

EXPERIMENTS = {
    "E1_no_gate": [dict(seed=s, gate=False, **BEST) for s in DEV],
    "E2_naive_pm": [dict(seed=s, pm="naive", **BEST) for s in DEV],
    "E3_adversarial_pm": [dict(seed=s, pm="adversarial", **BEST) for s in DEV],
    "E4_signal": [dict(seed=s, signal=g, anchor=an) for an in (False, True) for g in ("zero", "prior", "prior_mom")
                  for s in DEV],
    "E6_drift_tau": [dict(seed=s, anchor=True, signal="zero", drift=d, tau=t) for d in (0.02, 0.04, 0.06, 0.08)
                     for t in (0.05, 0.2, 1.0) for s in range(3)],
    "E7_heldout": [dict(seed=s, **BEST) for s in range(100, 110)]
                  + [dict(seed=s, scenario="stress", **BEST) for s in range(200, 210)],
}


def job(kw):
    t0 = time.perf_counter()
    res = run(Config(**kw))
    rep = audit(res)
    out = summarize(res, rep)
    out.update(config=asdict(res.cfg), ledger_hash=res.ledger_hash(), wall_s=time.perf_counter() - t0)
    return out


def _agg(rows, keys):
    return {k: dict(mean=float(np.mean([r[k] for r in rows])), min=float(np.min([r[k] for r in rows])),
                    max=float(np.max([r[k] for r in rows]))) for k in keys}


def main(names):
    OUT.mkdir(exist_ok=True)
    env = dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
               sklearn=sklearn.__version__, platform=platform.platform())
    for name in names:
        t0 = time.perf_counter()
        with Pool(min(12, len(EXPERIMENTS[name]))) as pool:
            rows = pool.map(job, EXPERIMENTS[name])
        (OUT / f"{name}.json").write_text(json.dumps(dict(env=env, runs=rows), indent=1, default=float))
        print(f"{name}: {len(rows)} runs in {time.perf_counter() - t0:.0f}s")
        for r in rows:
            c = r["config"]
            print(f"  seed={c['seed']:>3} {c['scenario']:6} pm={c['pm']:11} gate={c['gate']!s:5} sig={c['signal']:9} "
                  f"drift={c['drift']:.2f} tau={c['tau']:.2f} | active={r['active_breaches']} unsuit={r['unsuitable_trades']} "
                  f"passive_open={r['passive_open_nonexempt']} exempt={r['passive_open_exempt']} "
                  f"riskAct={r['risk_budget_active']} volExcDays={r['risk_budget_exceed_days']} | "
                  f"Sharpe={r['sharpe_median']:.2f} bm={r['bench_sharpe_median']:.2f} gap={r['sharpe_gap_median']:+.2f} "
                  f"TO={r['turnover_median']:.2f}/{r['turnover_max']:.2f} cost={r['cost_bps_median']:.1f}bp "
                  f"volOK={r['vol_within_cap_frac']:.2f} rej={r['gate_rejections']} noTrade={r['no_trade']} "
                  f"remed={r['remediated']} t={r['wall_s']:.0f}s")


if __name__ == "__main__":
    main(sys.argv[1:] or list(EXPERIMENTS))
