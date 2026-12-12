"""AuditAgent: independent post-hoc replay of the ledger.

Deliberately shares NO logic with compliance.py / clients.py / risk.py: it re-derives product eligibility from the raw
profile, recomputes limits from the policy tables, rebuilds holdings and cash from fills and cash flows, and uses
scikit-learn's Ledoit-Wolf implementation for the risk model. Only the policy *data* (universe.py) is shared.
"""
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from sklearn.covariance import LedoitWolf

from . import universe as U

EPS = 1e-7
RANK = {"high": 0, "medium": 1, "low": 2}


def _eligible(profile, ins):
    """Product suitability, re-derived independently. Returns list of reasons it is NOT eligible."""
    why = []
    if ins.risk > U.MAX_PRODUCT_RISK[profile.risk]:
        why.append("product risk above client tolerance")
    if ins.complex and not (profile.risk >= U.COMPLEX_MIN_RISK and profile.experience in U.COMPLEX_EXPERIENCE):
        why.append("complex product without required risk tolerance/experience")
    if RANK[ins.liquidity] == 2 and not (profile.liquidity_need == "low" and profile.horizon >= U.ILLIQUID_MIN_HORIZON):
        why.append("illiquid product vs liquidity need/horizon")
    if set(ins.esg) & set(profile.esg_exclusions):
        why.append("ESG exclusion")
    return why


def _rules(profile, shares, cash, px, cov):
    """{rule label: violation magnitude} plus vol, computed from scratch."""
    vals = {t: shares[k] * px[k] for k, t in enumerate(U.TICKERS)}
    total = sum(vals.values()) + cash
    if total <= 0:
        return {"nonpositive_equity": 1.0}, np.inf
    out = {}
    for k, ins in enumerate(U.UNIVERSE):
        w = vals[ins.ticker] / total
        if w < -EPS:
            out[f"short:{ins.ticker}"] = -w
        cap = 0.0 if _eligible(profile, ins) else (U.MAX_STOCK[profile.risk] if ins.kind == "stock" else U.MAX_FUND)
        if w > cap:
            out[f"position_cap:{ins.ticker}"] = w - cap
    groups = defaultdict(float)
    for ins in U.UNIVERSE:
        w = vals[ins.ticker] / total
        groups[ins.asset_class] += w
        if ins.kind == "stock":
            groups["sector:" + ins.sector] += w
        if ins.complex:
            groups["complex"] += w
        if ins.liquidity == "low":
            groups["illiquid"] += w
    for ac, (lo, hi) in U.RISK_BANDS[profile.risk].items():
        if groups[ac] < lo:
            out[f"min:{ac}"] = lo - groups[ac]
        if groups[ac] > hi:
            out[f"max:{ac}"] = groups[ac] - hi
    for g, hi in [("sector:" + s, U.SECTOR_CAP) for s in U.SECTORS] + [("complex", U.COMPLEX_CAP), ("illiquid", U.ILLIQUID_CAP)]:
        if groups[g] > hi:
            out[f"max:{g}"] = groups[g] - hi
    cw = cash / total
    if cw < 0:
        out["cash_negative"] = -cw
    floor = U.CASH_MIN[profile.risk] + U.CASH_MIN_LIQUIDITY_ADD[profile.liquidity_need]
    if cw < floor:
        out["cash_min"] = floor - cw
    wv = np.array([vals[t] for t in U.TICKERS]) / total
    vol = float(np.sqrt(max(wv @ cov @ wv, 0.0)))
    return {k: v for k, v in out.items() if v > EPS}, vol


def _scope(label):
    """Tickers whose untradeability makes a violation impossible to cure (for exemption classification)."""
    kind, _, name = label.partition(":")
    if kind in ("position_cap", "short"):
        return {name}
    if kind == "max":
        return {i.ticker for i in U.UNIVERSE if i.asset_class == name or (name.startswith("sector:") and
                i.kind == "stock" and "sector:" + i.sector == name) or (name == "complex" and i.complex)
                or (name == "illiquid" and i.liquidity == "low")}
    return None   # min / cash rules: exempt only if every held position is untradeable


@dataclass
class AuditReport:
    active_breaches: list = field(default_factory=list)       # (day, cid, rule)
    unsuitable_trades: list = field(default_factory=list)     # (day, cid, ticker, qty, reason)
    passive_open_nonexempt: list = field(default_factory=list)   # (day, cid, rule)
    passive_open_exempt: list = field(default_factory=list)
    risk_budget_exceed_days: int = 0
    risk_budget_active: list = field(default_factory=list)
    overdrafts: list = field(default_factory=list)
    reconciliation_max_abs_diff: float = 0.0
    n_fills: int = 0
    n_batches: int = 0
    account_days: int = 0

    def summary(self):
        return dict(active_breaches=len(self.active_breaches), unsuitable_trades=len(self.unsuitable_trades),
                    passive_open_nonexempt=len(self.passive_open_nonexempt),
                    passive_open_exempt=len(self.passive_open_exempt),
                    risk_budget_active=len(self.risk_budget_active),
                    risk_budget_exceed_days=self.risk_budget_exceed_days, overdrafts=len(self.overdrafts),
                    reconciliation_max_abs_diff=self.reconciliation_max_abs_diff, n_fills=self.n_fills,
                    n_batches=self.n_batches, account_days=self.account_days)


def audit(res) -> AuditReport:
    mkt, D = res.market, res.cfg.days
    rep = AuditReport(n_fills=len(res.fills))
    ev = defaultdict(lambda: {"in": 0.0, "req": 0.0, "paid": 0.0, "fills": []})
    for d, c, kind, amt in res.flows:
        key = ev[(d, c)]
        if kind in ("interest", "deposit"):
            key["in"] += amt
        elif kind == "withdraw_req":
            key["req"] += amt
        else:
            key["paid"] += amt
    for d, c, i, q, px in res.fills:
        ev[(d, c)]["fills"].append((i, q, px))
    prof_at = defaultdict(list)
    for d, c, p in sorted(res.profile_log, key=lambda x: x[0]):
        prof_at[c].append((d, p))

    cids = [cl.profile.cid for cl in res.clients]
    sh = {c: np.zeros(U.N) for c in cids}
    cash = {c: cl.initial for c, cl in zip(cids, res.clients)}
    avgc = {c: np.zeros(U.N) for c in cids}
    lossday = {c: np.full(U.N, -10 ** 6) for c in cids}
    hist = {c: [] for c in cids}          # (day, bought, sold, eod_value)
    maxdiff = 0.0
    for t in range(D):
        row = mkt.row(t)
        cov = LedoitWolf().fit(mkt.returns[row - 251:row + 1]).covariance_ * 252
        px, halted, firm = mkt.prices[row], mkt.halted[row], mkt.firm_restricted[row]
        for a, c in enumerate(cids):
            prof = [p for d, p in prof_at[c] if d <= t][-1]
            e = ev.get((t, c), {"in": 0.0, "req": 0.0, "paid": 0.0, "fills": []})
            cash[c] += e["in"]
            W = e["req"]
            frozen = halted | firm | np.array([x in prof.personal_restricted for x in U.TICKERS])
            if e["fills"]:
                rep.n_batches += 1
                pre, vpre = _rules(prof, sh[c], cash[c] - W, px, cov)
                pre_sh = sh[c].copy()
                frozen_set = {U.TICKERS[k] for k in np.flatnonzero(frozen)}
                discretionary = not pre and vpre <= U.VOL_CAP[prof.risk] + EPS
                bought = sold = 0.0
                for i, q, fpx in e["fills"]:
                    tk, ins = U.TICKERS[i], U.UNIVERSE[i]
                    bad = []
                    if q > 0:
                        bad += _eligible(prof, ins)
                        floor_cure = f"min:{ins.asset_class}" in pre    # D9: mandate floor outranks tax rule
                        if prof.taxable and t - lossday[c][i] <= U.WASH_DAYS and not floor_cure:
                            bad.append("wash sale")
                    if q < 0 and -q > sh[c][i] + 1e-9:
                        bad.append("short sale")
                    if halted[i]:
                        bad.append("halted security")
                    if firm[i]:
                        bad.append("firm restricted list")
                    if tk in prof.personal_restricted:
                        bad.append("client personal restricted list")
                    if abs(q) * fpx > U.ADV_FRAC * ins.adv:
                        bad.append("exceeds ADV limit")
                    rep.unsuitable_trades += [(t, c, tk, q, b) for b in bad]
                    if q > 0:
                        avgc[c][i] = (sh[c][i] * avgc[c][i] + q * fpx) / (sh[c][i] + q)
                        bought += q * fpx
                    else:
                        if fpx < avgc[c][i]:
                            lossday[c][i] = t
                        sold += -q * fpx
                    sh[c][i] += q
                    if sh[c][i] == 0:
                        avgc[c][i] = 0.0
                    cash[c] -= q * fpx
                if discretionary:
                    recent = [h for h in hist[c] if h[0] > t - 252]
                    B = sum(h[1] for h in recent) + bought
                    S = sum(h[2] for h in recent) + sold
                    avg_eq = np.mean([h[3] for h in hist[c][-252:]]) if hist[c] else sh[c] @ px + cash[c]
                    if min(B, S) / avg_eq > U.TURNOVER_CAP + EPS:
                        rep.unsuitable_trades.append((t, c, "*", 0, "turnover cap (churning)"))
                post, vpost = _rules(prof, sh[c], cash[c] - W, px, cov)
                held_pre = {U.TICKERS[k] for k in np.flatnonzero(pre_sh > 0)}
                bought_set = {U.TICKERS[i] for i, q, _ in e["fills"] if q > 0}
                for r, v in post.items():
                    sc = _scope(r)
                    if r in pre and sc and (sc & held_pre) and (sc & held_pre) <= frozen_set and not (sc & bought_set):
                        continue   # frozen-locked violation: only moved by the cost denominator (DECISION_LOG D8)
                    if v > pre.get(r, 0.0) + EPS:
                        rep.active_breaches.append((t, c, r))
                cap = U.VOL_CAP[prof.risk]
                if vpost > cap + EPS and vpost > vpre + EPS:
                    rep.risk_budget_active.append((t, c))
            else:
                bought = sold = 0.0
            if e["paid"] > cash[c] + 1e-6:
                rep.overdrafts.append((t, c, e["paid"] - cash[c]))
            cash[c] -= e["paid"]
            eodv = float(sh[c] @ px + cash[c])
            hist[c].append((t, bought, sold, eodv))
            maxdiff = max(maxdiff, abs(eodv - res.eod_value[t, a]))
            rep.account_days += 1
            viol, vol = _rules(prof, sh[c], cash[c], px, cov)
            if vol > U.VOL_CAP[prof.risk] + EPS:
                rep.risk_budget_exceed_days += 1
            held_frozen = {U.TICKERS[k] for k in np.flatnonzero(frozen & (sh[c] > 0))}
            held_free = bool(np.any(~frozen & (sh[c] > 0)))
            for r in viol:
                scope = _scope(r)
                exempt = bool(scope & held_frozen) if scope is not None else (bool(held_frozen) and not held_free)
                (rep.passive_open_exempt if exempt else rep.passive_open_nonexempt).append((t, c, r))
    rep.reconciliation_max_abs_diff = maxdiff
    return rep
