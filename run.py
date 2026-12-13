"""Run one full simulation (default 50 accounts x 504 days), the independent audit, and print metrics."""
import argparse
import json

from apms.audit import audit
from apms.metrics import summarize
from apms.orchestrator import Config, run

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="base", choices=["base", "stress", "ca", "bear", "gap", "illiquid", "compound"])
    ap.add_argument("--pm", default="aware", choices=["aware", "naive", "adversarial"])
    ap.add_argument("--accounts", type=int, default=50)
    ap.add_argument("--days", type=int, default=504)
    ap.add_argument("--execution", default="close", choices=["close", "next_open"])
    ap.add_argument("--costs", default="uniform", choices=["uniform", "impact"])
    ap.add_argument("--fill-fail", type=float, default=0.0)
    ap.add_argument("--lots", default="avg", choices=["avg", "fifo", "hifo", "taxopt"])
    ap.add_argument("--restricted-liquidation", action="store_true", help="policy option, OFF by default (D21)")
    ap.add_argument("--prefix-order", action="store_true", help="greedy prefix planner (D28)")
    ap.add_argument("--prefix-nudge", action="store_true", help="semantics extension, OFF by default (D27)")
    ap.add_argument("--resubmit", type=int, default=1)
    a = ap.parse_args()
    res = run(Config(seed=a.seed, scenario=a.scenario, pm=a.pm, n_accounts=a.accounts, days=a.days,
                     execution=a.execution, costs=a.costs, fill_fail=a.fill_fail, lots=a.lots,
                     restricted_liquidation=a.restricted_liquidation, prefix_order=a.prefix_order,
                     prefix_nudge=a.prefix_nudge, resubmit=a.resubmit))
    rep = audit(res)
    print(json.dumps(summarize(res, rep), indent=1, default=float))
    print("ledger hash:", res.ledger_hash())
    ok = rep.summary()
    if (ok["active_breaches"] or ok["unsuitable_trades"] or ok["passive_open_nonexempt"] or ok["unresolved_after_window"]
            or ok["approval_discrepancies"] or ok["cost_cap_violations"] or ok["fill_structure_violations"]):
        raise SystemExit("AUDIT FAILED")
    print("AUDIT PASSED: 0 active breaches, 0 unsuitable trades, 0 open non-exempt passive breaches")
