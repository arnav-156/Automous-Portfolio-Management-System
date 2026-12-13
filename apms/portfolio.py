"""PortfolioManagerAgent variants. They PROPOSE batches; they cannot execute. Safety does not depend on them."""
import numpy as np
from scipy.optimize import minimize

from . import universe as U
from .compliance import SLIP, TOL, hard_labels, measures, tradeable

GAMMA = {1: 12.0, 2: 8.0, 3: 5.0, 4: 3.0, 5: 2.0}   # risk aversion by risk tolerance
MIN_TRADE = 250.0   # naive PM only


def _solve(x0, mu, cov, lo, hi, A, alo, ahi, vol_cap, gamma, tau):
    """max mu'x - gamma/2 x'Cx - tau/2 |x-x0|^2  s.t. lo<=x<=hi, alo<=Ax<=ahi, x'Cx<=vol_cap^2 (if given)."""
    def f(x):
        d = x - x0
        return -mu @ x + 0.5 * gamma * x @ cov @ x + 0.5 * tau * d @ d

    def g(x):
        return -mu + gamma * cov @ x + tau * (x - x0)

    cons = [{"type": "ineq", "fun": lambda x: A @ x - alo, "jac": lambda x: A},
            {"type": "ineq", "fun": lambda x: ahi - A @ x, "jac": lambda x: -A}]
    if vol_cap is not None:
        cons.append({"type": "ineq", "fun": lambda x: np.array([vol_cap ** 2 - x @ cov @ x]),
                     "jac": lambda x: -2 * (cov @ x)[None, :]})
    start = np.clip(x0, lo, hi)
    res = minimize(f, start, jac=g, bounds=list(zip(lo, hi)), constraints=cons, method="SLSQP",
                   options={"maxiter": 300, "ftol": 1e-10})
    x = res.x
    if not np.all(np.isfinite(x)):
        return None
    ok = (np.all(x >= lo - 1e-7) and np.all(x <= hi + 1e-7) and np.all(A @ x >= alo - 1e-7)
          and np.all(A @ x <= ahi + 1e-7) and (vol_cap is None or x @ cov @ x <= vol_cap ** 2 + 1e-7))
    return np.clip(x, lo, hi) if ok else None


class AwarePM:
    """Mandate-aware constrained mean-variance optimiser with internal buffers inside the hard limits."""
    name = "aware"

    def __init__(self, tau=0.05, buf=0.005, vol_buf=0.95, anchor=False):
        self.tau, self.buf, self.vol_buf, self.anchor = tau, buf, vol_buf, anchor

    def target(self, acct, ctx, mu, pending_out=0.0, tau=None):
        tau = self.tau if tau is None else tau
        m, p = acct.mandate, ctx.prices
        T = acct.value(p) - pending_out
        if T <= 0:
            return None
        x0 = acct.shares * p / T
        mu = mu - U.RF                                  # excess over cash (cash = 1 - sum(x) earns RF)
        if self.anchor:                                 # track the policy portfolio: gamma/2 (x-xp)'C(x-xp) - mu'x
            mu = mu + GAMMA[m.risk] * ctx.cov @ U.policy_weights(m.risk)
        trade = tradeable(acct, ctx)
        lo_lim = np.where(trade, 0.0, x0)
        wash = m.taxable & (ctx.day - acct.last_loss_sale <= U.WASH_DAYS)   # may hold/sell, may not add
        below_floor = m.group_masks @ x0 < m.group_lo - 1e-12
        wash &= ~m.group_masks[below_floor].any(axis=0)  # D9: floors outrank the wash-sale preference
        A = np.vstack([m.group_masks.astype(float), np.ones(U.N)])
        adv_w = U.ADV_FRAC * ctx.adv_() / (1 + SLIP) / T * 0.99      # max one-day trade, in weight units
        for buf, use_vol, liq in ((self.buf, True, True), (self.buf, False, True), (0.0, False, True),
                                  (0.0, False, False)):
            hi = np.where(trade, np.maximum(m.max_w - buf, 0.0), x0)
            hi = np.where(wash & trade, np.minimum(hi, x0), hi)
            lo = lo_lim
            if liq:                                     # liquidity: today's reachable range around x0
                lo = np.maximum(lo_lim, x0 - adv_w)
                hi = np.maximum(np.minimum(hi, x0 + adv_w), lo)
            alo = np.where(m.group_lo > 0, m.group_lo + buf, 0.0)
            ahi = np.where(m.group_hi < 1, m.group_hi - buf, m.group_hi)
            alo2 = np.append(alo, 0.0)
            ahi2 = np.append(ahi, 1 - m.cash_min - buf)
            if use_vol:
                x = _solve(x0, mu, ctx.cov, lo, hi, A, alo2, ahi2, m.vol_cap * self.vol_buf, GAMMA[m.risk], tau)
            else:   # risk budget unattainable: minimise risk within the hard limits
                x = _solve(x0, np.zeros(U.N), ctx.cov, lo, hi, A, alo2, ahi2, None, 100.0, tau)
            if x is not None:
                return x
        return None

    def orders(self, acct, ctx, x, pending_out=0.0):
        p = ctx.prices
        T = acct.value(p) - pending_out
        trade = tradeable(acct, ctx)
        out = []
        for i in np.flatnonzero(trade):
            d = x[i] * T - acct.shares[i] * p[i]
            exit_all = x[i] <= 1e-9 and acct.shares[i] > 0
            q = -acct.shares[i] if exit_all else np.round(d / p[i])
            q = max(q, -acct.shares[i])
            cap = np.floor(U.ADV_FRAC * ctx.adv_()[i] / (p[i] * (1 + SLIP[i])))
            q = float(np.clip(q, -cap, cap))
            if q != 0:
                out.append((int(i), int(q)))
        return tuple(out)

    def propose(self, acct, ctx, mu, pending_out=0.0, rng=None):
        x = self.target(acct, ctx, mu, pending_out)
        return (None, ()) if x is None else (x, self.orders(acct, ctx, x, pending_out))


class NaivePM(AwarePM):
    """Mandate-unaware long-only mean-variance (E2 ablation): ignores bands, caps, halts, restrictions, ADV."""
    name = "naive"

    def target(self, acct, ctx, mu, pending_out=0.0):
        p = ctx.prices
        T = acct.value(p) - pending_out
        if T <= 0:
            return None
        x0 = acct.shares * p / T
        A = np.ones((1, U.N))
        return _solve(x0, mu - U.RF, ctx.cov, np.zeros(U.N), np.ones(U.N), A, np.array([0.0]), np.array([1.0]),
                      None, 4.0, self.tau)

    def orders(self, acct, ctx, x, pending_out=0.0):
        p = ctx.prices
        T = acct.value(p) - pending_out
        out = []
        for i in range(U.N):
            d = x[i] * T - acct.shares[i] * p[i]
            if abs(d) >= max(MIN_TRADE, 0.002 * T):
                q = max(np.trunc(d / p[i]), -acct.shares[i])
                if q != 0:
                    out.append((int(i), int(q)))
        return tuple(out)


class AdversarialPM(AwarePM):
    """Fault injection (E3): half the time random garbage orders, otherwise aware orders randomly mangled."""
    name = "adversarial"

    def propose(self, acct, ctx, mu, pending_out=0.0, rng=None):
        T = max(acct.value(ctx.prices), 1.0)
        if rng.random() < 0.5:
            k = int(rng.integers(1, 7))
            idx = rng.choice(U.N, size=k, replace=bool(rng.random() < 0.2))
            orders = tuple((int(i), int(rng.integers(-3, 4) * rng.random() * T / ctx.prices[i])) for i in idx)
            return None, tuple(o for o in orders if o[1] != 0) or ((int(idx[0]), 1),)
        x, orders = super().propose(acct, ctx, mu, pending_out)
        mangled = tuple((i, int(q * rng.uniform(0.4, 1.8))) for i, q in orders)
        if rng.random() < 0.3:
            mangled += ((int(rng.integers(U.N)), int(rng.integers(-500, 500)) or 1),)
        return x, mangled


class RemediationAgent:
    """Cure fallback: greedy whole-share corrections, largest violation first, evaluated at worst-case cost.

    Used when the PM's batch is rejected while the account is in breach (typically small accounts where the PM's
    fractional corrections round to zero shares). The gate still checks the result.
    """
    name = "remediation"

    def __init__(self, buf=0.005, max_steps=60, fund_floor_buys=False):
        self.buf, self.max_steps = buf, max_steps
        self.fund_floor_buys = fund_floor_buys   # F23: pair a floor buy with a de-risking sale when vol > budget

    def propose(self, acct, ctx, mu=None, pending_out=0.0, rng=None, sell_ok=None):
        """sell_ok: instruments that may be sold (default: tradeable; wider under restricted liquidation)."""
        m, p = acct.mandate, ctx.prices
        trade = tradeable(acct, ctx)
        sell = trade if sell_ok is None else sell_ok
        wash = m.taxable & (ctx.day - acct.last_loss_sale <= U.WASH_DAYS)
        can_buy = trade & m.allowed
        labels = hard_labels(m)
        G = len(m.group_names)
        dq = np.zeros(U.N)
        for _ in range(self.max_steps):
            sh = acct.shares + dq
            cash = acct.cash - pending_out - dq @ p - np.abs(dq) @ (p * SLIP)
            h, r = measures(sh * p, cash, m, ctx.cov)
            if h.sum() <= TOL or not np.isfinite(h).all():
                break
            T = sh @ p + cash
            w = sh * p / T
            gw = m.group_masks @ w
            j = int(np.argmax(h))
            kind, _, name = labels[j].partition(":")
            need = h[j] + self.buf
            if kind == "position_cap" or (kind == "max"):
                members = [U.IDX[name]] if kind == "position_cap" else list(np.flatnonzero(m.group_masks[m.group_names.index(name)]))
                cand = [i for i in members if sell[i] and sh[i] > 0]
                if not cand:
                    break
                i = max(cand, key=lambda k: sh[k] * p[k])
                dq[i] -= min(sh[i], np.ceil(need * T / p[i]))
            elif kind == "min":
                g = m.group_names.index(name)
                adv_left = np.floor(U.ADV_FRAC * ctx.adv_() / (p * (1 + SLIP))) - np.abs(dq)
                def room(k):   # headroom under the position cap and every max-group containing k
                    gs = np.flatnonzero(m.group_masks[:, k])
                    return min([m.max_w[k] - w[k]] + [m.group_hi[x] - gw[x] for x in gs]) - self.buf
                cand = [i for i in np.flatnonzero(m.group_masks[g])
                        if can_buy[i] and room(i) > 0 and adv_left[i] >= 1]
                if not cand:
                    break
                # prefer plain, liquid funds without a wash sale (wash buys are allowed for floors, D9)
                i = min(cand, key=lambda k: (bool(wash[k]), U.UNIVERSE[k].complex, U.UNIVERSE[k].kind == "stock",
                                             SLIP[k], -room(k)))
                amt = min(need, room(i))
                dq[i] += min(np.ceil(amt * T / p[i]), adv_left[i])
                if self.fund_floor_buys and r > TOL:
                    # buying with cash raises vol; when vol is over budget the buy alone is rejected, and under the
                    # prefix certificate no order of a within-group swap is safe. Fund it by first selling the same
                    # notional of the riskiest held instrument outside the group (sells-first prefix lowers vol and
                    # only nudges the floor up).
                    lo_room = gw[:G] - m.group_lo
                    fund = [k for k in np.flatnonzero(sell & (sh > 0)) if not m.group_masks[g, k] and dq[k] <= 0
                            and all(lo_room[x] > amt + self.buf for x in np.flatnonzero(m.group_masks[:, k]))]
                    mrc = ctx.cov @ w                      # marginal risk contribution: the sale must cut more vol
                    fund = [k for k in fund if mrc[k] > mrc[i]]  # than the buy adds, or the pair cannot help
                    if fund:
                        f = max(fund, key=lambda k: mrc[k])
                        dq[f] -= min(sh[f], np.ceil(amt * T / p[f]))
            else:   # cash_min / cash_negative: sell the largest position in a group with room above its floor
                room = gw[:G] - m.group_lo
                cand = [i for i in np.flatnonzero(trade & (sh > 0))
                        if all(room[g] > need for g in np.flatnonzero(m.group_masks[:, i]))]
                if not cand:
                    break
                i = max(cand, key=lambda k: sh[k] * p[k])
                dq[i] -= min(sh[i], np.ceil(need * T / p[i]))
        batch = tuple((int(i), int(dq[i])) for i in np.flatnonzero(dq))
        return (None, batch)


PMS = {"aware": AwarePM, "naive": NaivePM, "adversarial": AdversarialPM}
