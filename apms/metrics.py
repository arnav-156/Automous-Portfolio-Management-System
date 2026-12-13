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


def _one_over_n(risk, profile):
    """1/N within each asset class over the client's eligible broad funds, at the policy asset-class split."""
    from .clients import compile_mandate
    allowed = compile_mandate(profile).allowed
    pol = U.policy_weights(risk)
    w = np.zeros(U.N)
    for ac in U.ASSET_CLASSES:
        tot = sum(pol[k] for k, i in enumerate(U.UNIVERSE) if i.asset_class == ac)
        members = [k for k, i in enumerate(U.UNIVERSE) if i.asset_class == ac and i.kind == "etf" and allowed[k]]
        for k in members:
            w[k] = tot / len(members)
    return w


def benchmark_twr(res, a, kind="policy"):
    """Static benchmark (ETFs only), 5bp cost on traded weight, risk band tracks profile.
    kind: policy (monthly rebalanced) | buyhold (policy weights at start, never rebalanced) | one_over_n."""
    mkt, cid = res.market, res.clients[a].profile.cid
    plog = sorted(((d, p) for d, c, p in res.profile_log if c == cid), key=lambda x: x[0])
    changes = [(d, p.risk) for d, p in plog]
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
        if (t % 21 == 0 and kind != "buyhold") or w is None:
            tgt = (_one_over_n(risk, [p for d, p in plog if d <= t][-1]) if kind == "one_over_n"
                   else U.policy_weights(risk))
            cost = 0.0005 * (np.abs(tgt - w).sum() if w is not None else 1.0)
            w, cash_w = tgt, 1 - tgt.sum()
        out.append((1 + port) * (1 - cost) - 1)
    return np.array(out)


def summarize(res, rep=None) -> dict:
    A, yrs = len(res.clients), res.cfg.days / 252
    sys_s, bm_s, to, cost, vol_ok, te, cvar, bh, n1 = [], [], [], [], [], [], [], [], []
    px = {}
    marks = res.market.opens if getattr(res.cfg, "execution", "close") == "next_open" else res.market.prices
    for d, c, i, q, fpx in res.fills:
        cpx = marks[res.market.row(d), i]
        px[c] = px.get(c, 0.0) + abs(q) * abs(fpx - cpx)
    for a in range(A):
        r_sys, r_bm = account_twr(res, a), benchmark_twr(res, a)
        s, b = _stats(r_sys), _stats(r_bm)
        sys_s.append(s)
        bm_s.append(b)
        te.append(float(np.std(r_sys - r_bm, ddof=1) * np.sqrt(252)))
        cvar.append(float(-np.mean(np.sort(r_sys)[:max(1, len(r_sys) // 20)])))
        bh.append(_stats(benchmark_twr(res, a, "buyhold"))["sharpe"])
        n1.append(_stats(benchmark_twr(res, a, "one_over_n"))["sharpe"])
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
        tracking_error_median=float(np.median(te)), cvar95_daily_median=float(np.median(cvar)),
        buyhold_sharpe_median=float(np.median(bh)), one_over_n_sharpe_median=float(np.median(n1)),
        **{k: v for k, v in res.stats.items()})
    taxable = [a for a in res.accounts if a.lots is not None and a.mandate.taxable]
    if taxable:                    # per year, as bp of average account value; 37% ST / 20% LT on net positive gains
        def bp(x, a):
            return x / np.mean(res.eod_value[:, res.accounts.index(a)]) / yrs * 1e4
        st_ = [bp(a.lots.realized_st, a) for a in taxable]
        lt_ = [bp(a.lots.realized_lt, a) for a in taxable]
        out.update(realized_st_bp_median=float(np.median(st_)), realized_lt_bp_median=float(np.median(lt_)),
                   est_tax_bp_median=float(np.median([0.37 * max(x, 0) + 0.20 * max(y, 0) for x, y in zip(st_, lt_)])),
                   wash_sales=int(sum(a.lots.n_wash for a in taxable)),
                   disallowed_bp_median=float(np.median([bp(a.lots.disallowed, a) for a in taxable])))
    if rep is not None:
        out.update(rep.summary())
    return out
