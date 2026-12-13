"""AuditAgent: independent post-hoc replay of the ledger.

Deliberately shares NO logic with compliance.py / clients.py / risk.py / tax.py / execution.py: it re-derives
product eligibility from the raw profile, recomputes limits from its own reference policy specification
(policy_ref.py - no policy table is imported from universe.py), rebuilds holdings, cash, corporate actions and tax
lots from fills and cash flows, and uses scikit-learn's Ledoit-Wolf implementation for the risk model. Only ticker
identity (index order), market data and the public approval-hash recipe are shared.

Phase 2 additions: per-batch replay (each consumed approval separately), approval-log verification (re-hash,
state fingerprint vs the auditor's own replay, single use, mark digest, fill structure = prefix with at most one
trailing partial), fill price within the cost cap, open/close phases for next-open execution, restricted
liquidation policy, independent lot replay, exemption episodes with reasons and durations.
"""
import hashlib
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
from sklearn.covariance import LedoitWolf

from . import policy_ref as R
from . import universe as U   # ticker identity / index order only (U.TICKERS, U.N)

EPS = 1e-7
TICK = U.TICKERS
CAP = np.array([R.COST_CAP_BPS[R.PRODUCTS[t]["liquidity"]] / 1e4 for t in TICK])


def _eligible(profile, ticker):
    """Product suitability, re-derived independently from the reference spec. Returns reasons it is NOT eligible."""
    pr, why = R.PRODUCTS[ticker], []
    if pr["rating"] > R.RISK[profile.risk]["max_rating"]:
        why.append("product risk above client tolerance")
    if pr["complex"] and not (profile.risk >= R.COMPLEX_RULE["min_risk"]
                              and profile.experience in R.COMPLEX_RULE["experience"]):
        why.append("complex product without required risk tolerance/experience")
    if pr["illiquid"] and not (profile.liquidity_need == R.ILLIQUID_RULE["liquidity_need"]
                               and profile.horizon >= R.ILLIQUID_RULE["min_horizon"]):
        why.append("illiquid product vs liquidity need/horizon")
    if pr["tags"] & set(profile.esg_exclusions):
        why.append("ESG exclusion")
    return why


def _rules(profile, shares, cash, px, cov):
    """{rule label: violation magnitude} plus vol, computed from scratch."""
    vals = {t: shares[k] * px[k] for k, t in enumerate(TICK)}
    total = sum(vals.values()) + cash
    if total <= 0:
        return {"nonpositive_equity": 1.0}, np.inf
    out, pol = {}, R.RISK[profile.risk]
    groups = defaultdict(float)
    for t, pr in R.PRODUCTS.items():
        w = vals[t] / total
        if w < -EPS:
            out[f"short:{t}"] = -w
        cap = 0.0 if _eligible(profile, t) else (pol["stock_cap"] if pr["type"] == "stock" else R.FUND_CAP)
        if w > cap:
            out[f"position_cap:{t}"] = w - cap
        groups[pr["asset_class"]] += w
        if pr["type"] == "stock":
            groups["sector:" + pr["sector"]] += w
        if pr["complex"]:
            groups["complex"] += w
        if pr["illiquid"]:
            groups["illiquid"] += w
    for ac, (lo, hi) in pol["bands"].items():
        if groups[ac] < lo:
            out[f"min:{ac}"] = lo - groups[ac]
        if groups[ac] > hi:
            out[f"max:{ac}"] = groups[ac] - hi
    caps = {g: R.SECTOR_CAP for g in groups if g.startswith("sector:")}
    caps.update(complex=R.COMPLEX_CAP, illiquid=R.ILLIQUID_CAP)
    for g, hi in caps.items():
        if groups[g] > hi:
            out[f"max:{g}"] = groups[g] - hi
    cw = cash / total
    if cw < 0:
        out["cash_negative"] = -cw
    floor = pol["cash_min"] + R.CASH_ADDON[profile.liquidity_need]
    if cw < floor:
        out["cash_min"] = floor - cw
    wv = np.array([vals[t] for t in TICK]) / total
    vol = float(np.sqrt(max(wv @ cov @ wv, 0.0)))
    return {k: v for k, v in out.items() if v > EPS}, vol


def _scope(label):
    """Tickers whose untradeability makes a violation impossible to cure (for exemption classification)."""
    kind, _, name = label.partition(":")
    if kind in ("position_cap", "short"):
        return {name}
    if kind == "max":
        return {t for t, p in R.PRODUCTS.items() if p["asset_class"] == name or (name.startswith("sector:") and
                p["type"] == "stock" and "sector:" + p["sector"] == name) or (name == "complex" and p["complex"])
                or (name == "illiquid" and p["illiquid"])}
    return None   # min / cash rules: exempt only if every held position is untradeable


def _sig(cid, day, phase, batch, state, digest):
    return hashlib.sha256(repr((cid, day, phase, tuple(batch), state, digest)).encode()).hexdigest()


def _digest(px):
    return hashlib.sha256(np.round(np.asarray(px, dtype=float), 8).tobytes()).hexdigest()[:16]


class _Lots:
    """Independent tax-lot replay (spec: planning/NEXT_PHASE_ARCHITECTURE.md s.8)."""

    def __init__(self, method):
        self.m, self.book, self.losses, self.n = method, defaultdict(list), defaultdict(list), 0
        self.real = self.dis = 0.0

    def buy(self, i, q, px, day, taxable):
        extra, need = 0.0, q
        if taxable:
            for L in self.losses[i]:
                if need > 0 and L["open"] > 0 and day - L["day"] <= R.WASH_TRADING_DAYS:
                    take = min(L["open"], need)
                    extra += take * L["lps"]
                    L["open"] -= take
                    need -= take
        self.dis += extra
        self.book[i].append(dict(q=q, b=(q * px + extra) / q, d=day, s=self.n))
        self.n += 1

    def _order(self, L, px, day):
        if self.m == "fifo":
            return (L["d"], L["s"])
        if self.m == "hifo":
            return (-L["b"], L["d"], L["s"])
        g = px - L["b"]
        return ((0, g) if g < 0 else ((1 if day - L["d"] > 252 else 2), g)) + (L["d"], L["s"])

    def sell(self, i, q, px, day, taxable):
        left, pnl, st, lt = q, 0.0, 0.0, 0.0
        for L in sorted(self.book[i], key=lambda L: self._order(L, px, day)):
            if left == 0:
                break
            take = min(left, L["q"])
            g = take * (px - L["b"])
            pnl += g
            if day - L["d"] > 252:
                lt += g
            else:
                st += g
            L["q"] -= take
            left -= take
        self.book[i] = sorted((L for L in self.book[i] if L["q"] > 0), key=lambda L: (L["d"], L["s"]))
        if taxable and pnl < 0:
            lps, open_ = -pnl / q, q
            for L in self.book[i]:
                if day - L["d"] <= R.WASH_TRADING_DAYS and open_ > 0:
                    take = min(L["q"], open_)
                    L["b"] += take * lps / L["q"]
                    self.dis += take * lps
                    open_ -= take
            frac = lps * open_ / -pnl
            st, lt = (st if st > 0 else st * frac), (lt if lt > 0 else lt * frac)
            if open_ > 0:
                self.losses[i].append(dict(day=day, lps=lps, open=open_))
        self.real += st + lt
        return pnl

    def split(self, i, k):
        for L in self.book[i]:
            L["q"] *= k
            L["b"] /= k
        for L in self.losses[i]:
            L["lps"] /= k
            L["open"] *= k


@dataclass
class AuditReport:
    active_breaches: list = field(default_factory=list)       # (day, cid, rule)
    unsuitable_trades: list = field(default_factory=list)     # (day, cid, ticker, qty, reason)
    passive_open_nonexempt: list = field(default_factory=list)   # close execution: EOD (day, cid, rule)
    passive_open_exempt: list = field(default_factory=list)
    unresolved_after_window: list = field(default_factory=list)  # next_open: curable, still open after the open
    eod_awaiting_nonexempt: int = 0                           # next_open: EOD breach awaiting the next open
    eod_awaiting_exempt: int = 0
    nonexempt_episode_max_days: int = 0
    exempt_episodes: list = field(default_factory=list)       # (cid, rule, start, end, reason)
    risk_budget_exceed_days: int = 0
    risk_budget_active: list = field(default_factory=list)
    prefix_nudge_exempt: list = field(default_factory=list)   # (day, cid, rule, increase) - D27 option only
    overdrafts: list = field(default_factory=list)
    approval_discrepancies: list = field(default_factory=list)   # (day, cid, what)
    fill_structure_violations: list = field(default_factory=list)
    cost_cap_violations: list = field(default_factory=list)
    reconciliation_max_abs_diff: float = 0.0
    dividend_reconciliation_max_abs_diff: float = 0.0
    lot_reconciliation_max_abs_diff: float = 0.0
    n_fills: int = 0
    n_batches: int = 0
    account_days: int = 0

    def summary(self):
        reasons = defaultdict(int)
        for *_, why in self.exempt_episodes:
            reasons[why] += 1
        durs = [e - s + 1 for _, _, s, e, _ in self.exempt_episodes]
        return dict(active_breaches=len(self.active_breaches), unsuitable_trades=len(self.unsuitable_trades),
                    passive_open_nonexempt=len(self.passive_open_nonexempt),
                    passive_open_exempt=len(self.passive_open_exempt),
                    unresolved_after_window=len(self.unresolved_after_window),
                    eod_awaiting_nonexempt=self.eod_awaiting_nonexempt, eod_awaiting_exempt=self.eod_awaiting_exempt,
                    nonexempt_episode_max_days=self.nonexempt_episode_max_days,
                    exempt_episodes=len(self.exempt_episodes), exempt_episode_max_days=max(durs, default=0),
                    exempt_reasons=dict(reasons),
                    risk_budget_active=len(self.risk_budget_active),
                    prefix_nudge_exempt=len(self.prefix_nudge_exempt),
                    prefix_nudge_max_increase=max((x[3] for x in self.prefix_nudge_exempt), default=0.0),
                    risk_budget_exceed_days=self.risk_budget_exceed_days, overdrafts=len(self.overdrafts),
                    approval_discrepancies=len(self.approval_discrepancies),
                    fill_structure_violations=len(self.fill_structure_violations),
                    cost_cap_violations=len(self.cost_cap_violations),
                    reconciliation_max_abs_diff=self.reconciliation_max_abs_diff,
                    dividend_reconciliation_max_abs_diff=self.dividend_reconciliation_max_abs_diff,
                    lot_reconciliation_max_abs_diff=self.lot_reconciliation_max_abs_diff,
                    n_fills=self.n_fills, n_batches=self.n_batches, account_days=self.account_days)


def audit(res) -> AuditReport:
    cfg, mkt, D = res.cfg, res.market, res.cfg.days
    nxt = getattr(cfg, "execution", "close") == "next_open"
    liq_on = getattr(cfg, "restricted_liquidation", False)
    partial_ok = getattr(cfg, "costs", "uniform") == "impact" or getattr(cfg, "fill_fail", 0.0) > 0
    prefix = partial_ok and cfg.prefix_safe
    nudge = prefix and getattr(cfg, "prefix_nudge", False)
    method = getattr(cfg, "lots", "avg")
    rep = AuditReport(n_fills=len(res.fills))
    fl = defaultdict(lambda: defaultdict(float))
    for d, c, kind, amt in res.flows:
        fl[(d, c)][kind] += amt
    log = list(res.approval_log)
    fb = list(res.fill_batch or [])
    if len(fb) != len(res.fills):          # every fill must map to a batch; unmapped fills count as unapproved
        rep.approval_discrepancies.append((-1, -1, f"{len(res.fills)} fills vs {len(fb)} fill->approval links"))
        fb = (fb + [-1] * len(res.fills))[:len(res.fills)]
    fb = [ix if 0 <= ix < len(log) else -1 for ix in fb]
    by_log, loose = defaultdict(list), defaultdict(list)
    for f, ix in zip(res.fills, fb):
        (by_log[ix] if ix >= 0 else loose[(f[0], f[1])]).append(f)
    batches = defaultdict(list)
    for ix, e in enumerate(log):
        batches[(e[0], e[1], e[2])].append((e, by_log.get(ix, [])))
    for (d, c), fs in loose.items():
        batches[(d, "open" if nxt else "close", c)].append((None, fs))
    prof_at = defaultdict(list)
    for d, c, p in sorted(res.profile_log, key=lambda x: x[0]):
        prof_at[c].append((d, p))

    cids = [cl.profile.cid for cl in res.clients]
    sh = {c: np.zeros(U.N) for c in cids}
    cash = {c: cl.initial for c, cl in zip(cids, res.clients)}
    avgc = {c: np.zeros(U.N) for c in cids}
    lossday = {c: np.full(U.N, -10 ** 6) for c in cids}
    lots = {c: _Lots(method) for c in cids} if method != "avg" else None
    trades = {c: [] for c in cids}        # (day, bought, sold) per executed batch
    eods = {c: [] for c in cids}
    nexec = defaultdict(int)
    seen = set()
    run_ex = {}                           # (cid, rule) -> (start, reason) for open exempt episodes
    run_nx = {}                           # (cid, rule) -> start for non-exempt EOD episodes
    maxdiff = divdiff = 0.0

    def prof_for(c, tau):
        return [p for d, p in prof_at[c] if d <= tau][-1]

    def frozen_sets(c, prof, halted, firm, viol):
        pers = {x for x in TICK if x in prof.personal_restricted}
        held = {TICK[k] for k in np.flatnonzero(sh[c] > 0)}
        hard_frozen = {TICK[k] for k in np.flatnonzero(halted)} | pers
        firm_set = {TICK[k] for k in np.flatnonzero(firm)}
        liq = set()
        if liq_on:
            for r in viol:
                sc = _scope(r)
                if sc and r.partition(":")[0] in ("position_cap", "max"):
                    liq |= (sc & held & firm_set) - hard_frozen
        return (hard_frozen | firm_set) - liq, held, liq, firm_set, hard_frozen

    def do_batch(c, t, phase, px, cov, halted, firm, W, entry, fills, prof):
        rep.n_batches += 1
        if entry is None:
            rep.approval_discrepancies.append((t, c, "fills without an approval"))
            batch = tuple((i, q) for _, _, i, q, _ in fills)
        else:
            _, ph, _, batch, state, dig, appr = entry
            if _sig(c, t, ph, batch, state, dig) != appr:
                rep.approval_discrepancies.append((t, c, "approval hash does not match log entry"))
            if appr in seen:
                rep.approval_discrepancies.append((t, c, "approval used twice"))
            seen.add(appr)
            if dig != _digest(px):
                rep.approval_discrepancies.append((t, c, "approval marks differ from market marks"))
            if (state[1] != tuple(int(x) for x in sh[c]) or abs(state[0] - cash[c]) > 1e-5
                    or state[2] != nexec[c]):
                rep.approval_discrepancies.append((t, c, "approval state fingerprint differs from replayed state"))
            nexec[c] += 1
            for j, (_, _, i, q, _) in enumerate(fills):      # fills = ordered prefix, at most one trailing partial
                ok = j < len(batch) and batch[j][0] == i and q * batch[j][1] > 0 and abs(q) <= abs(batch[j][1])
                if prefix and j < len(fills) - 1 and ok and abs(q) != abs(batch[j][1]):
                    ok = False
                if not ok and not prefix:                     # ablation: any in-order subset of the batch
                    ok = any(bi == i and q * bq > 0 and abs(q) <= abs(bq) for bi, bq in batch)
                if not ok:
                    rep.fill_structure_violations.append((t, c, TICK[i], q))
        pre, vpre = _rules(prof, sh[c], cash[c] - W, px, cov)
        frozen_set, held_pre, liq, firm_set, hard_frozen = frozen_sets(c, prof, halted, firm, pre)
        cap_v = R.RISK[prof.risk]["vol_cap"]
        discretionary = not pre and vpre <= cap_v + EPS
        bought = sold = 0.0
        for _, _, i, q, fpx in fills:
            tk, pr = TICK[i], R.PRODUCTS[TICK[i]]
            bad = []
            if q > 0:
                bad += _eligible(prof, tk)
                floor_cure = f"min:{pr['asset_class']}" in pre    # D9: mandate floor outranks tax rule
                if prof.taxable and t - lossday[c][i] <= R.WASH_TRADING_DAYS and not floor_cure:
                    bad.append("wash sale")
            if q < 0 and -q > sh[c][i] + 1e-9:
                bad.append("short sale")
            if halted[i]:
                bad.append("halted security")
            if tk in firm_set and not (q < 0 and tk in liq):
                bad.append("firm restricted list")
            if tk in prof.personal_restricted:
                bad.append("client personal restricted list")
            if abs(q) * fpx > R.ADV_PCT / 100 * (pr["adv"] if mkt.adv is None else mkt.adv[mkt.row(t), i]):
                bad.append("exceeds ADV limit")
            rep.unsuitable_trades += [(t, c, tk, q, b) for b in bad]
            slip = (fpx / px[i] - 1) * (1 if q > 0 else -1)
            if not -1e-12 <= slip <= CAP[i] + 1e-12:
                rep.cost_cap_violations.append((t, c, tk, slip))
            if q > 0:
                avgc[c][i] = (sh[c][i] * avgc[c][i] + q * fpx) / (sh[c][i] + q)
                bought += q * fpx
                if lots:
                    lots[c].buy(i, q, fpx, t, prof.taxable)
            else:
                loss = lots[c].sell(i, -q, fpx, t, prof.taxable) < 0 if lots else fpx < avgc[c][i]
                if loss:
                    lossday[c][i] = t
                sold += -q * fpx
            sh[c][i] += q
            if sh[c][i] == 0:
                avgc[c][i] = 0.0
            cash[c] -= q * fpx
        if discretionary and fills:
            recent = [h for h in trades[c] if h[0] > t - 252]
            B = sum(h[1] for h in recent) + bought
            S = sum(h[2] for h in recent) + sold
            avg_eq = np.mean(eods[c][-252:]) if eods[c] else sh[c] @ px + cash[c]
            if min(B, S) / avg_eq > R.TURNOVER_PCT / 100 + EPS:
                rep.unsuitable_trades.append((t, c, "*", 0, "turnover cap (churning)"))
        trades[c].append((t, bought, sold))
        post, vpost = _rules(prof, sh[c], cash[c] - W, px, cov)
        bought_set = {TICK[i] for _, _, i, q, _ in fills if q > 0}
        traded_set = {TICK[i] for _, _, i, q, _ in fills}
        stopped = entry is not None and (len(fills) < len(batch) or any(abs(f[3]) != abs(b[1]) for f, b in zip(fills, batch)))
        for r, v in post.items():
            sc = _scope(r)
            if r in pre and sc and (sc & held_pre) and (sc & held_pre) <= frozen_set and not (sc & bought_set):
                continue   # frozen-locked violation: only moved by the cost denominator (DECISION_LOG D8)
            if (nudge and stopped and r in pre and sc and r.partition(":")[0] in ("position_cap", "max")
                    and not (sc & traded_set) and v > pre[r] + EPS):
                rep.prefix_nudge_exempt.append((t, c, r, v - pre[r]))
                continue   # batch stopped at a prefix; untraded breached scope moved only by costs (D27)
            if v > pre.get(r, 0.0) + EPS:
                rep.active_breaches.append((t, c, r))
        if vpost > cap_v + EPS and vpost > vpre + EPS:
            rep.risk_budget_active.append((t, c))

    def classify(c, prof, viol, halted, firm):
        """Split violations into (non-exempt, {rule: reason} exempt). Exempt = every held position in the rule's
        scope is untradeable (scope rules), or every held position is untradeable (min / cash rules)."""
        frozen_set, held, liq, firm_set, hard_frozen = frozen_sets(c, prof, halted, firm, viol)
        nonex, ex = [], {}
        for r in viol:
            sc = _scope(r)
            scope_held = (sc & held) if sc is not None else held
            if scope_held and scope_held <= frozen_set:
                why = "halted" if scope_held <= {TICK[k] for k in np.flatnonzero(halted)} else (
                    "firm restricted list" if scope_held & firm_set else "personal restricted list")
                ex[r] = why
            else:
                nonex.append(r)
        return nonex, ex

    for t in range(D):
        row = mkt.row(t)
        cov_c = LedoitWolf().fit(mkt.returns[row - 251:row + 1]).covariance_ * 252
        halted, firm = mkt.halted[row], mkt.firm_restricted[row]
        if mkt.split is not None:                                  # corporate actions before the open
            for c in cids:
                d = float(sh[c] @ mkt.div[row])
                divdiff = max(divdiff, abs(d - fl[(t, c)]["dividend"]))
                cash[c] += d
                for i in np.flatnonzero(mkt.split[row] != 1.0):
                    k = mkt.split[row, i]
                    sh[c][i] *= k
                    avgc[c][i] /= k
                    if lots:
                        lots[c].split(i, k)
        if nxt and t > 0:                                          # ---- open phase
            px_o = mkt.opens[row]
            cov_o = LedoitWolf().fit(mkt.returns[row - 252:row]).covariance_ * 252
            for c in cids:
                prof = prof_for(c, t)
                W = fl[(t - 1, c)]["withdraw_req"]
                for entry, fills in batches.get((t, "open", c), []):
                    do_batch(c, t, "open", px_o, cov_o, halted, firm, W, entry, fills, prof)
                viol, _ = _rules(prof, sh[c], cash[c] - W, px_o, cov_o)
                nonex, _ = classify(c, prof, viol, halted, firm)
                rep.unresolved_after_window += [(t, c, r) for r in nonex]
                paid = fl[(t, c)]["withdraw_paid"]
                if paid > cash[c] + 1e-6:
                    rep.overdrafts.append((t, c, paid - cash[c]))
                cash[c] -= paid
        px = mkt.prices[row]                                       # ---- close phase
        for a, c in enumerate(cids):
            prof = prof_for(c, t + 0.5 if nxt else t)
            e = fl[(t, c)]
            cash[c] += e["interest"] + e["deposit"]
            if not nxt:
                W = e["withdraw_req"]
                for entry, fills in batches.get((t, "close", c), []):
                    do_batch(c, t, "close", px, cov_c, halted, firm, W, entry, fills, prof)
                if e["withdraw_paid"] > cash[c] + 1e-6:
                    rep.overdrafts.append((t, c, e["withdraw_paid"] - cash[c]))
                cash[c] -= e["withdraw_paid"]
            eodv = float(sh[c] @ px + cash[c])
            eods[c].append(eodv)
            maxdiff = max(maxdiff, abs(eodv - res.eod_value[t, a]))
            rep.account_days += 1
            viol, vol = _rules(prof, sh[c], cash[c], px, cov_c)
            if vol > R.RISK[prof.risk]["vol_cap"] + EPS:
                rep.risk_budget_exceed_days += 1
            nonex, ex = classify(c, prof, viol, halted, firm)
            if nxt:
                rep.eod_awaiting_nonexempt += len(nonex)
                rep.eod_awaiting_exempt += len(ex)
            else:
                rep.passive_open_nonexempt += [(t, c, r) for r in nonex]
                rep.passive_open_exempt += [(t, c, r) for r in ex]
            for r in nonex:
                run_nx.setdefault((c, r), t)
                rep.nonexempt_episode_max_days = max(rep.nonexempt_episode_max_days, t - run_nx[(c, r)] + 1)
            for k in [k for k in run_nx if k[0] == c and k[1] not in nonex]:
                del run_nx[k]
            for r, why in ex.items():
                run_ex.setdefault((c, r), (t, why))
            for k in [k for k in run_ex if k[0] == c and k[1] not in ex]:
                s, why = run_ex.pop(k)
                rep.exempt_episodes.append((k[0], k[1], s, t - 1, why))
    for (c, r), (s, why) in run_ex.items():
        rep.exempt_episodes.append((c, r, s, D - 1, why))
    rep.reconciliation_max_abs_diff = maxdiff
    rep.dividend_reconciliation_max_abs_diff = divdiff
    if lots:
        diff = 0.0
        for acct in res.accounts:
            mine, eng = lots[acct.cid], acct.lots
            for i in range(U.N):
                a = sorted((L["q"], L["b"]) for L in mine.book[i])
                b = sorted((lot[0], lot[1]) for lot in eng.lots[i] if lot[0] > 0)
                if len(a) != len(b):
                    diff = max(diff, float("inf"))
                    continue
                diff = max([diff] + [abs(x[0] - y[0]) + abs(x[1] - y[1]) for x, y in zip(a, b)])
                diff = max(diff, abs(sum(q for q, _ in a) - sh[acct.cid][i]))
            diff = max(diff, abs(mine.real - eng.realized_st - eng.realized_lt), abs(mine.dis - eng.disallowed))
        rep.lot_reconciliation_max_abs_diff = diff
    return rep
