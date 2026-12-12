"""ComplianceAgent: deterministic pre-trade gate (shield). The only path to execution.

Gate rule: a batch is approved only if every order passes the trade-level rules and, at BOTH cost extremes
(zero slippage and maximum slippage), no violation measure is created or worsened. Every measure is monotone in
total fill cost, so the two extremes bound every possible fill (planning/SYSTEM_ARCHITECTURE.md section 5).
"""
import hashlib
from dataclasses import dataclass, field

import numpy as np

from . import universe as U

TOL = 1e-9
SLIP = np.array([U.MAX_SLIP[i.liquidity] for i in U.UNIVERSE])
ADV = np.array([i.adv for i in U.UNIVERSE])


@dataclass(frozen=True)
class DayCtx:
    day: int
    prices: np.ndarray
    halted: np.ndarray
    firm_restricted: np.ndarray
    cov: np.ndarray


def hard_labels(m) -> list:
    t = U.TICKERS
    return ([f"short:{x}" for x in t] + ["cash_negative"] + [f"position_cap:{x}" for x in t]
            + [f"min:{g}" for g in m.group_names] + [f"max:{g}" for g in m.group_names] + ["cash_min"])


def measures(values: np.ndarray, cash: float, m, cov: np.ndarray):
    """Violation magnitudes (weight units). Returns (hard_vector, risk_budget_excess)."""
    T = values.sum() + cash
    if T <= 0:
        return np.full(2 * U.N + 2 + 2 * len(m.group_names), np.inf), np.inf
    w = values / T
    g = m.group_masks @ w
    hard = np.concatenate([np.maximum(0, -w), [max(0.0, -cash / T)], np.maximum(0, w - m.max_w),
                           np.maximum(0, m.group_lo - g), np.maximum(0, g - m.group_hi),
                           [max(0.0, m.cash_min - cash / T)]])
    vol = float(np.sqrt(max(w @ cov @ w, 0.0)))
    return hard, max(0.0, vol - m.vol_cap)


def tradeable(acct, ctx) -> np.ndarray:
    return ~(ctx.halted | ctx.firm_restricted | acct.mandate.personal_restricted)


def frozen_locked(acct, ctx, dq) -> np.ndarray:
    """Mask over the hard-measure vector: rules whose held scope is entirely untradeable and which the batch does
    not buy into. Such a violation can only move through market prices or the account's total value (e.g. the
    transaction costs of trades in OTHER securities), so the no-worsening rule cannot apply to it (DECISION_LOG D8)."""
    m, G = acct.mandate, len(acct.mandate.group_names)
    untrad = ~tradeable(acct, ctx)
    held = acct.shares > 0
    grp = np.array([(m.group_masks[g] & held).any() and not (m.group_masks[g] & held & ~untrad).any()
                    and not (dq[m.group_masks[g]] > 0).any() for g in range(G)], dtype=bool)
    return np.concatenate([np.zeros(U.N + 1, bool), untrad & held, np.zeros(G, bool), grp, [False]])


def batch_hash(acct, day, batch) -> str:
    """Binds an approval to the account, day, exact batch AND the account state it was checked against."""
    state = (acct.cash, tuple(acct.shares.tolist()), len(acct.trades))
    return hashlib.sha256(repr((acct.cid, day, tuple(batch), state)).encode()).hexdigest()


@dataclass
class Decision:
    approved: bool
    reasons: list = field(default_factory=list)
    failed: set = field(default_factory=set)      # order indices failing trade-level rules
    approval: str | None = None
    cure: bool = False


class ComplianceAgent:
    def __init__(self):
        self._approvals = set()
        self.checks = 0
        self.rejections = 0

    def trade_failures(self, acct, batch, ctx, wash_ok=None) -> dict:
        """wash_ok: instruments in an asset class whose minimum is breached; buying them may incur a wash sale
        (mandate compliance outranks tax optimisation, DECISION_LOG D9)."""
        m, fails, seen = acct.mandate, {}, set()
        wash_ok = np.zeros(U.N, bool) if wash_ok is None else wash_ok
        ok = tradeable(acct, ctx)
        for k, (i, q) in enumerate(batch):
            why = None
            if q == 0 or q != int(q):
                why = "non-integer/zero qty"
            elif i in seen:
                why = "duplicate instrument in batch"
            elif not ok[i]:
                why = "halted or restricted"
            elif q > 0 and not m.allowed[i]:
                why = "product not suitable for client"
            elif q > 0 and m.taxable and ctx.day - acct.last_loss_sale[i] <= U.WASH_DAYS and not wash_ok[i]:
                why = "wash-sale window"
            elif q < 0 and -q > acct.shares[i] + 1e-9:
                why = "sell exceeds holding (short)"
            elif abs(q) * ctx.prices[i] * (1 + SLIP[i]) > U.ADV_FRAC * ADV[i]:
                why = "order exceeds ADV limit"
            seen.add(i)
            if why:
                fails[k] = why
        return fails

    def check(self, acct, batch, ctx, pending_out: float = 0.0) -> Decision:
        self.checks += 1
        d = self._check(acct, batch, ctx, pending_out)
        if d.approved:
            d.approval = batch_hash(acct, ctx.day, batch)
            self._approvals.add(d.approval)
        else:
            self.rejections += 1
        return d

    def _check(self, acct, batch, ctx, pending_out):
        if not batch:
            return Decision(False, ["empty batch"])
        m, p = acct.mandate, ctx.prices
        pre0, _ = measures(acct.shares * p, acct.cash - pending_out, m, ctx.cov)
        G = len(m.group_names)
        min_breached = pre0[2 * U.N + 1:2 * U.N + 1 + G] > TOL
        wash_ok = (m.group_masks[min_breached]).any(axis=0)
        fails = self.trade_failures(acct, batch, ctx, wash_ok)
        if fails:
            return Decision(False, sorted(set(fails.values())), set(fails))
        idx = np.array([i for i, _ in batch])
        dq = np.zeros(U.N)
        dq[idx] = [q for _, q in batch]
        cash0 = acct.cash - pending_out
        pre_h, pre_r = measures(acct.shares * p, cash0, m, ctx.cov)
        exempt = frozen_locked(acct, ctx, dq) & (pre_h > TOL)
        pre_h = np.where(exempt, 0.0, pre_h)
        hard_cure = pre_h.sum() > TOL
        cure = hard_cure or pre_r > TOL          # mandated corrections are exempt from the turnover cap
        v1 = (acct.shares + dq) * p
        cash_best = cash0 - dq @ p
        cash_worst = cash_best - np.abs(dq) @ (p * SLIP)
        reasons = []
        for cash in (cash_best, cash_worst):
            h, r = measures(v1, cash, m, ctx.cov)
            h = np.where(exempt, 0.0, h)
            bad = np.where(pre_h > TOL, h > pre_h + TOL, h > TOL)
            if bad.any():
                labels = hard_labels(m)
                reasons += [f"creates/worsens {labels[j]}" for j in np.flatnonzero(bad)]
            if (r > pre_r + TOL) if pre_r > TOL else (r > TOL):
                reasons.append("creates/worsens risk-budget (vol cap) excess")
            if hard_cure and not h.sum() < pre_h.sum() - TOL:
                reasons.append("cure-mode batch does not reduce violations")
            elif cure and not hard_cure and not r < pre_r - TOL:
                reasons.append("cure-mode batch does not reduce risk-budget excess")
        if not cure:
            buy_hi = np.maximum(dq, 0) @ (p * (1 + SLIP))
            sell_hi = np.maximum(-dq, 0) @ (p * (1 + SLIP))
            b, s, avg_eq = acct.rolling_flows(ctx.day)
            avg_eq = avg_eq if avg_eq > 0 else acct.shares @ p + acct.cash
            if min(b + buy_hi, s + sell_hi) / avg_eq > U.TURNOVER_CAP:
                reasons.append("turnover cap (quantitative suitability)")
        return Decision(not reasons, sorted(set(reasons)), cure=cure)

    def consume(self, approval, acct, day, batch) -> bool:
        """Single-use approval bound to the exact batch and unchanged account state."""
        if approval is None or approval != batch_hash(acct, day, batch) or approval not in self._approvals:
            return False
        self._approvals.discard(approval)
        return True
