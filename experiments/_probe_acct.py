"""Scratch probe (F23): why a floor breach stays open under SEL in the gap scenario."""
import sys
import numpy as np
from experiments.run_phase2 import SEL
from apms.orchestrator import Config, Engine
from apms.compliance import DayCtx, measures, hard_labels
from apms import orchestrator as O

seed, cid, day = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
e = Engine(Config(**dict(SEL, seed=seed, scenario="gap", n_accounts=cid + 1)))
for t in range(day):
    e.step(t)
a, m = e.accts[cid], e.mkt
for d in (day, day + 1):
    row = m.row(d)
    ctx = DayCtx(d, m.opens[row], m.halted[row], m.firm_restricted[row], e.cov, None if m.adv is None else m.adv[row], "open")
    h, rr = measures(a.shares * ctx.prices, a.cash - e.pending[cid], a.mandate, e.cov)
    print(d, [(l, round(x, 4)) for l, x in zip(hard_labels(a.mandate), h) if x > 1e-7], "risk", round(rr, 4), "cash", round(a.cash), "pend", e.pending[cid])
    print("  queued", e.queued[cid])
    _, rb = e.remed.propose(a, ctx, e.mu, e.pending[cid], sell_ok=e.comp.sell_ok(a, ctx, a.cash))
    print("  remed", rb)
    for b in (e.queued[cid], rb):
        if b:
            g = e.comp.prefix_order(a, b, ctx, e.pending[cid]) if len(b) > 1 else b
            for o in (O._ordered(b, "sell"), O._ordered(b, "buy"), g):
                print("   ", None if o is None else e.comp.check(a, o, ctx, e.pending[cid]).reasons[:4])
    n0 = len(e.ex.fills)
    e.step(d)
    print("  fills", e.ex.fills[n0:n0 + 8], "stats", {k: v for k, v in e.ex.stats.items()})
