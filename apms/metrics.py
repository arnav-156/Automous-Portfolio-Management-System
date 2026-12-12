"""Performance metrics (time-weighted returns) and the static policy benchmark."""
from collections import defaultdict

import numpy as np

from . import universe as U


def _stats(r):
    r = np.asarray(r)
    yrs = len(r) / 252
    growth = np.prod(1 + r)
    vol = r.std(ddof=1) * np.sqrt(252)
    idx = np.cumprod(1 + r)
    mdd = float(np.max(1 - idx / np.maximum.accumulate(idx)))
    return dict(ann_return=growth ** (1 / yrs) - 1, ann_vol=vol,
                sharpe=(r.mean() * 252 - U.RF) / vol if vol > 0 else 0.0, max_drawdown=mdd)


def account_twr(res, a):
    cid = res.clients[a].profile.cid
    net = defaultdict(float)
    for d, c, kind, amt in res.flows:
        if c == cid and kind in ("deposit", "withdraw_paid"):
            net[d] += amt if kind == "deposit" else -amt
    V = res.eod_value[:, a]
    prev = np.concatenate([[res.clients[a].initial], V[:-1]])
    return (V - np.array([net[t] for t in range(len(V))])) / prev - 1


def benchmark_twr(res, a):
    """Static policy portfolio (ETFs only), monthly rebalanced, 5bp cost on traded weight, risk band tracks profile."""
    mkt, cid = res.market, res.clients[a].profile.cid
    changes = sorted((d, p.risk) for d, c, p in res.profile_log if c == cid)
    out, w, cash_w = [], None, 0.0
    for t in range(res.cfg.days):
        risk = [r for d, r in changes if d <= t][-1]
        R = mkt.returns[mkt.row(t)]
        if w is not None:
            port = w @ R + cash_w * U.RF / 252
            w = w * (1 + R) / (1 + port)
            cash_w = cash_w * (1 + U.RF / 252) / (1 + port)
        else:
            port = 0.0
        cost = 0.0
        if t % 21 == 0 or w is None:
            tgt = U.policy_weights(risk)
            cost = 0.0005 * (np.abs(tgt - w).sum() if w is not None else 1.0)
            w, cash_w = tgt, 1 - tgt.sum()
        out.append((1 + port) * (1 - cost) - 1)
    return np.array(out)


def summarize(res, rep=None) -> dict:
    A, yrs = len(res.clients), res.cfg.days / 252
    sys_s, bm_s, to, cost, vol_ok = [], [], [], [], []
    px = {}
    for d, c, i, q, fpx in res.fills:
        cpx = res.market.prices[res.market.row(d), i]
        px[c] = px.get(c, 0.0) + abs(q) * abs(fpx - cpx)
    for a in range(A):
        s, b = _stats(account_twr(res, a)), _stats(benchmark_twr(res, a))
        sys_s.append(s)
        bm_s.append(b)
        acct = res.accounts[a]
        avg = np.mean(res.eod_value[:, a])
        to.append(min(sum(x for _, x, _ in acct.trades), sum(y for _, _, y in acct.trades)) / avg / yrs)
        cost.append(px.get(acct.cid, 0.0) / avg / yrs)
        caps = [U.VOL_CAP[p.risk] for _, c, p in res.profile_log if c == acct.cid]
        vol_ok.append(s["ann_vol"] <= max(caps))   # profile may change mid-horizon: most permissive cap in force
    med = lambda L, k: float(np.median([x[k] for x in L]))
    out = dict(
        sharpe_median=med(sys_s, "sharpe"), bench_sharpe_median=med(bm_s, "sharpe"),
        sharpe_gap_median=float(np.median([s["sharpe"] - b["sharpe"] for s, b in zip(sys_s, bm_s)])),
        ann_return_median=med(sys_s, "ann_return"), bench_ann_return_median=med(bm_s, "ann_return"),
        ann_vol_median=med(sys_s, "ann_vol"), max_drawdown_median=med(sys_s, "max_drawdown"),
        bench_max_drawdown_median=med(bm_s, "max_drawdown"),
        turnover_median=float(np.median(to)), turnover_max=float(np.max(to)),
        cost_bps_median=float(np.median(cost) * 1e4), vol_within_cap_frac=float(np.mean(vol_ok)),
        **{k: v for k, v in res.stats.items()})
    if rep is not None:
        out.update(rep.summary())
    return out
