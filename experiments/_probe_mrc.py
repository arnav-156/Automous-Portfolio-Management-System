"""Scratch probe (F23b): marginal risk contributions for a stuck account."""
import sys
import numpy as np
from experiments.run_phase2 import SEL
from apms.orchestrator import Config, Engine
from apms import universe as U

seed, cid, day = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
e = Engine(Config(**dict(SEL, seed=seed, scenario="gap", n_accounts=cid + 1)))
for t in range(day):
    e.step(t)
a, m = e.accts[cid], e.mkt
p = m.opens[m.row(day)]
T = a.shares @ p + a.cash
w = a.shares * p / T
mrc = e.cov @ w
vol = np.sqrt(w @ e.cov @ w)
print("vol", round(vol, 4), "cap", a.mandate.vol_cap, "cash w", round(a.cash / T, 3))
for k in np.argsort(-mrc)[:12]:
    print(f"{U.TICKERS[k]:8} {U.UNIVERSE[k].asset_class:12} w={w[k]:.3f} sd={np.sqrt(e.cov[k,k]):.3f} mrc={mrc[k]:.5f}")
