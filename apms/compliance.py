"""ComplianceAgent: deterministic pre-trade gate (shield). The only path to execution.

Gate rule: a batch is approved only if every order passes the trade-level rules and, at BOTH cost extremes
(zero slippage and maximum slippage), no violation measure is created or worsened. Every measure is monotone in
total fill cost, so the two extremes bound every possible fill (planning/SYSTEM_ARCHITECTURE.md section 5).

Phase 2 (planning/NEXT_PHASE_ARCHITECTURE.md):
- prefix_safe: the rule is also checked for every prefix of the ordered batch, which makes it sound for sequential
  execution with cancel-on-partial-fill (section 3: measures are quasi-convex in one order's fill).
- restricted_liquidation (default OFF): a firm-restricted security may be SOLD in cure mode when it is in the scope
  of a current hard violation (section 7). Halts and personal restrictions stay frozen on both sides.
- approvals bind phase and a digest of the marks; consumed approvals are logged for the auditor (section 5).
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
    adv: np.ndarray = None        # dollar ADV known before the session; None = static instrument ADV (phase 1)
    phase: str = "close"          # close | open

    def adv_(self):
        return ADV if self.adv is None else self.adv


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
    """Tradeable on both sides."""
    return ~(ctx.halted | ctx.firm_restricted | acct.mandate.personal_restricted)


def liquidatable(acct, ctx, pre_h) -> np.ndarray:
    """Firm-restricted (not halted, not personal), held, and in the scope of a current position-cap or max-group
    violation: may be sold under the restricted-liquidation policy."""
    m, G = acct.mandate, len(acct.mandate.group_names)
    cand = ctx.firm_restricted & ~ctx.halted & ~m.personal_restricted & (acct.shares > 0)
    cap_v = pre_h[U.N + 1:2 * U.N + 1] > TOL
    max_v = pre_h[2 * U.N + 1 + G:2 * U.N + 1 + 2 * G] > TOL
    in_max = (m.group_masks[max_v]).any(axis=0) if max_v.any() else np.zeros(U.N, bool)
    return cand & (cap_v | in_max)


def frozen_locked(acct, ctx, dq, sell_ok=None) -> np.ndarray:
    """Mask over the hard-measure vector: rules whose held scope is entirely untradeable and which the batch does
    not buy into. Such a violation can only move through market prices or the account's total value (e.g. the
    transaction costs of trades in OTHER securities), so the no-worsening rule cannot apply to it (DECISION_LOG D8).
    sell_ok: instruments that are not tradeable but may be sold (restricted liquidation) - not locked."""
    m, G = acct.mandate, len(acct.mandate.group_names)
    untrad = ~tradeable(acct, ctx)
    if sell_ok is not None:
        untrad = untrad & ~sell_ok
    held = acct.shares > 0
    grp = np.array([(m.group_masks[g] & held).any() and not (m.group_masks[g] & held & ~untrad).any()
                    and not (dq[m.group_masks[g]] > 0).any() for g in range(G)], dtype=bool)
    return np.concatenate([np.zeros(U.N + 1, bool), untrad & held, np.zeros(G, bool), grp, [False]])


def untouched(m, dq) -> np.ndarray:
    """Mask over the hard-measure vector: position caps and max groups whose scope dq trades nothing in. Such a
    measure's numerator is unchanged, so it can move only through total value, i.e. transaction costs (D27)."""
    tr = dq != 0
    grp = ~(m.group_masks & tr).any(axis=1)
    return np.concatenate([np.zeros(U.N + 1, bool), ~tr, np.zeros(len(m.group_names), bool), grp, [False]])


def fingerprint(acct) -> tuple:
    return (round(float(acct.cash), 6), tuple(int(x) for x in acct.shares.tolist()), len(acct.trades))


def price_digest(prices) -> str:
    return hashlib.sha256(np.round(np.asarray(prices, dtype=float), 8).tobytes()).hexdigest()[:16]


def approval_hash(cid, day, phase, batch, state, digest) -> str:
    """Public recipe (the auditor re-derives it from the log)."""
    return hashlib.sha256(repr((cid, day, phase, tuple(batch), state, digest)).encode()).hexdigest()


def batch_hash(acct, ctx, batch) -> str:
    """Binds an approval to account, day, phase, exact ordered batch, the account state and the marks."""
    return approval_hash(acct.cid, ctx.day, ctx.phase, batch, fingerprint(acct), price_digest(ctx.prices))


@dataclass
class Decision:
    approved: bool
    reasons: list = field(default_factory=list)
    failed: set = field(default_factory=set)      # order indices failing trade-level rules
    approval: str | None = None
    cure: bool = False


class ComplianceAgent:
    def __init__(self, prefix_safe=False, restricted_liquidation=False, prefix_nudge=False):
        self.prefix_safe = prefix_safe
        self.restricted_liquidation = restricted_liquidation
        self.prefix_nudge = prefix_nudge
        self._approvals = set()
        self.log = []          # consumed approvals: (day, phase, cid, batch, state, digest, approval)
        self.checks = 0
        self.rejections = 0

    # ------------------------------------------------------------------ helpers shared with the monitor
    def sell_ok(self, acct, ctx, cash) -> np.ndarray:
        """Instruments that may be sold now (tradeable, or liquidatable under the restricted-liquidation policy)."""
        ok = tradeable(acct, ctx)
        if self.restricted_liquidation:
            pre_h, _ = measures(acct.shares * ctx.prices, cash, acct.mandate, ctx.cov)
            ok = ok | liquidatable(acct, ctx, pre_h)
        return ok

    def open_violation(self, acct, ctx, cash) -> bool:
        """Hard violations that a trade could still cure (frozen-locked ones excluded)."""
        h, _ = measures(acct.shares * ctx.prices, cash, acct.mandate, ctx.cov)
        liq = liquidatable(acct, ctx, h) if self.restricted_liquidation else None
        return np.where(frozen_locked(acct, ctx, np.zeros(U.N), liq), 0.0, h).sum() > TOL

    # ------------------------------------------------------------------ rules
    def trade_failures(self, acct, batch, ctx, wash_ok=None, liq=None) -> dict:
        """wash_ok: instruments in an asset class whose minimum is breached; buying them may incur a wash sale
        (mandate compliance outranks tax optimisation, DECISION_LOG D9). liq: liquidatable instruments."""
        m, fails, seen = acct.mandate, {}, set()
        wash_ok = np.zeros(U.N, bool) if wash_ok is None else wash_ok
        ok = tradeable(acct, ctx)
        adv = ctx.adv_()
        for k, (i, q) in enumerate(batch):
            why = None
            if q == 0 or q != int(q):
                why = "non-integer/zero qty"
            elif i in seen:
                why = "duplicate instrument in batch"
            elif not ok[i] and not (q < 0 and liq is not None and liq[i]):
                why = "halted or restricted"
            elif q > 0 and not m.allowed[i]:
                why = "product not suitable for client"
            elif q > 0 and m.taxable and ctx.day - acct.last_loss_sale[i] <= U.WASH_DAYS and not wash_ok[i]:
                why = "wash-sale window"
            elif q < 0 and -q > acct.shares[i] + 1e-9:
                why = "sell exceeds holding (short)"
            elif abs(q) * ctx.prices[i] * (1 + SLIP[i]) > U.ADV_FRAC * adv[i]:
                why = "order exceeds ADV limit"
            seen.add(i)
            if why:
                fails[k] = why
        return fails

    def check(self, acct, batch, ctx, pending_out: float = 0.0) -> Decision:
        self.checks += 1
        d = self._check(acct, batch, ctx, pending_out)
        if d.approved:
            d.approval = batch_hash(acct, ctx, batch)
            self._approvals.add(d.approval)
        else:
            self.rejections += 1
        return d

    def _state_reasons(self, acct, dq, ctx, cash0, pre_h, pre_r, exempt, tag=""):
        """No-worsening of every measure for the post-trade state of dq, at both cost extremes."""
        m, p = acct.mandate, ctx.prices
        v1 = (acct.shares + dq) * p
        cash_best = cash0 - dq @ p
        cash_worst = cash_best - np.abs(dq) @ (p * SLIP)
        reasons, hs, rs = [], [], []
        for cash in (cash_best, cash_worst):
            h, r = measures(v1, cash, m, ctx.cov)
            h = np.where(exempt, 0.0, h)
            bad = np.where(pre_h > TOL, h > pre_h + TOL, h > TOL)
            if bad.any():
                labels = hard_labels(m)
                reasons += [f"{tag}creates/worsens {labels[j]}" for j in np.flatnonzero(bad)]
            if (r > pre_r + TOL) if pre_r > TOL else (r > TOL):
                reasons.append(f"{tag}creates/worsens risk-budget (vol cap) excess")
            hs.append(h)
            rs.append(r)
        return reasons, hs, rs

    def _check(self, acct, batch, ctx, pending_out):
        if not batch:
            return Decision(False, ["empty batch"])
        m, p = acct.mandate, ctx.prices
        cash0 = acct.cash - pending_out
        raw_h, pre_r = measures(acct.shares * p, cash0, m, ctx.cov)
        G = len(m.group_names)
        min_breached = raw_h[2 * U.N + 1:2 * U.N + 1 + G] > TOL
        wash_ok = (m.group_masks[min_breached]).any(axis=0)
        liq = liquidatable(acct, ctx, raw_h) if self.restricted_liquidation else None
        fails = self.trade_failures(acct, batch, ctx, wash_ok, liq)
        if fails:
            return Decision(False, sorted(set(fails.values())), set(fails))
        idx = np.array([i for i, _ in batch])
        dq = np.zeros(U.N)
        dq[idx] = [q for _, q in batch]
        exempt = frozen_locked(acct, ctx, dq, liq) & (raw_h > TOL)
        pre_h = np.where(exempt, 0.0, raw_h)
        hard_cure = pre_h.sum() > TOL
        cure = hard_cure or pre_r > TOL          # mandated corrections are exempt from the turnover cap
        trad = tradeable(acct, ctx)
        if liq is not None and not hard_cure and any(q < 0 and not trad[i] for i, q in batch):
            return Decision(False, ["restricted liquidation outside cure mode"])
        reasons, hs, rs = self._state_reasons(acct, dq, ctx, cash0, pre_h, pre_r, exempt)
        for h, r in zip(hs, rs):
            if hard_cure and not h.sum() < pre_h.sum() - TOL:
                reasons.append("cure-mode batch does not reduce violations")
            elif cure and not hard_cure and not r < pre_r - TOL:
                reasons.append("cure-mode batch does not reduce risk-budget excess")
        if self.prefix_safe and len(batch) > 1:   # every intermediate state of sequential execution (ARCH s.3)
            dqk = np.zeros(U.N)
            for k, (i, q) in enumerate(batch[:-1]):
                dqk[i] = q
                ex_k = exempt | (untouched(m, dqk) & (pre_h > TOL)) if self.prefix_nudge else exempt
                reasons += self._state_reasons(acct, dqk, ctx, cash0, pre_h, pre_r, ex_k, f"prefix {k + 1}: ")[0]
        if not cure:
            buy_hi = np.maximum(dq, 0) @ (p * (1 + SLIP))
            sell_hi = np.maximum(-dq, 0) @ (p * (1 + SLIP))
            b, s, avg_eq = acct.rolling_flows(ctx.day)
            avg_eq = avg_eq if avg_eq > 0 else acct.shares @ p + acct.cash
            if min(b + buy_hi, s + sell_hi) / avg_eq > U.TURNOVER_CAP:
                reasons.append("turnover cap (quantitative suitability)")
        return Decision(not reasons, sorted(set(reasons)), cure=cure)

    def prefix_order(self, acct, batch, ctx, pending_out=0.0):
        """Planning helper (untrusted output - the full check is re-run on it): greedy order of `batch` in which
        every prefix passes the no-worsening state rules. Sells (largest first) are tried before buys. None if the
        greedy finds no order."""
        m, p = acct.mandate, ctx.prices
        cash0 = acct.cash - pending_out
        raw_h, pre_r = measures(acct.shares * p, cash0, m, ctx.cov)
        liq = liquidatable(acct, ctx, raw_h) if self.restricted_liquidation else None
        dq = np.zeros(U.N)
        for i, q in batch:
            dq[i] += q
        exempt = frozen_locked(acct, ctx, dq, liq) & (raw_h > TOL)
        pre_h = np.where(exempt, 0.0, raw_h)
        rest = sorted(batch, key=lambda o: (o[1] > 0, -abs(o[1]) * p[o[0]]))
        out, dqk = [], np.zeros(U.N)
        while len(rest) > 1:
            for o in rest:
                trial = dqk.copy()
                trial[o[0]] += o[1]
                ex_k = exempt | (untouched(m, trial) & (pre_h > TOL)) if self.prefix_nudge else exempt
                if not self._state_reasons(acct, trial, ctx, cash0, pre_h, pre_r, ex_k)[0]:
                    out.append(o)
                    rest.remove(o)
                    dqk = trial
                    break
            else:
                return None
        return tuple(out + rest)

    def consume(self, approval, acct, ctx, batch) -> bool:
        """Single-use approval bound to the exact batch, unchanged account state and the same marks."""
        if approval is None or approval != batch_hash(acct, ctx, batch) or approval not in self._approvals:
            return False
        self._approvals.discard(approval)
        self.log.append((ctx.day, ctx.phase, acct.cid, tuple(batch), fingerprint(acct), price_digest(ctx.prices),
                         approval))
        return True
