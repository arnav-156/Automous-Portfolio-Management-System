"""Run one full simulation (default 50 accounts x 504 days), the independent audit, and print metrics."""
import argparse
import json

from apms.audit import audit
from apms.metrics import summarize
from apms.orchestrator import Config, run

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="base", choices=["base", "stress"])
    ap.add_argument("--pm", default="aware", choices=["aware", "naive", "adversarial"])
    ap.add_argument("--accounts", type=int, default=50)
    ap.add_argument("--days", type=int, default=504)
    a = ap.parse_args()
    res = run(Config(seed=a.seed, scenario=a.scenario, pm=a.pm, n_accounts=a.accounts, days=a.days))
    rep = audit(res)
    print(json.dumps(summarize(res, rep), indent=1, default=float))
    print("ledger hash:", res.ledger_hash())
    ok = rep.summary()
    if ok["active_breaches"] or ok["unsuitable_trades"] or ok["passive_open_nonexempt"]:
        raise SystemExit("AUDIT FAILED")
    print("AUDIT PASSED: 0 active breaches, 0 unsuitable trades, 0 open non-exempt passive breaches")
