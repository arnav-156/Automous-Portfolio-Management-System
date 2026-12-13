"""ExecutionAgent and the account book. Executes only batches carrying a valid, unused compliance approval.

Phase 2: optional square-root impact behind a marketable limit at mark*(1 +- cap) (cost never exceeds the gate's
bound; excess becomes an unfilled remainder), random venue partial fills, cancel-on-partial sequencing (the gate's
prefix certificate covers exactly these reachable states), per-account RNG streams, tax lots, corporate actions.
"""
from dataclasses import dataclass, field

import numpy as np

from . import universe as U
from .compliance import SLIP
from .tax import LotBook

HALF_SPREAD = np.array([{"high": 0.0002, "medium": 0.0008, "low": 0.0025}[i.liquidity] for i in U.UNIVERSE])
IMPACT_Y = 0.7          # square-root law prefactor (Zarinelli et al. 2015: 0.5-1.0)


@dataclass
class Account:
    cid: int
    mandate: object
    cash: float
    shares: np.ndarray = field(default_factory=lambda: np.zeros(U.N))
    avg_cost: np.ndarray = field(default_factory=lambda: np.zeros(U.N))
    last_loss_sale: np.ndarray = field(default_factory=lambda: np.full(U.N, -10 ** 6))
    trades: list = field(default_factory=list)     # (day, buy_value, sell_value) - one entry per executed batch
    eod_values: list = field(default_factory=list)
    lots: LotBook = None                           # None = average-cost basis (phase 1)

    def value(self, prices):
        return float(self.shares @ prices + self.cash)

    def rolling_flows(self, day, window=252):
        b = sum(x for d, x, _ in self.trades if d > day - window)
        s = sum(y for d, _, y in self.trades if d > day - window)
        recent = self.eod_values[-window:]
        return b, s, (float(np.mean(recent)) if recent else 0.0)


def corporate_actions(acct, div, split) -> float:
    """Apply ex-date dividends ($/pre-split share) and forward splits before the open. Returns cash credited."""
    d = float(acct.shares @ div)
    acct.cash += d
    for i in np.flatnonzero(split != 1.0):
        k = split[i]
        acct.shares[i] *= k
        acct.avg_cost[i] /= k
        if acct.lots is not None:
            acct.lots.split(i, k)
    return d


class UnapprovedBatch(Exception):
    pass


class ExecutionAgent:
    def __init__(self, compliance, seed: int, require_approval: bool = True, costs="uniform", fill_fail=0.0,
                 prefix_cancel=True, per_account_rng=False):
        self.compliance = compliance
        self.seed = seed
        self.rng = np.random.default_rng(seed + 20_000)
        self.rngs = {}
        self.per_account_rng = per_account_rng
        self.require_approval = require_approval   # False only for the E1 "no gate" ablation experiment
        self.costs, self.fill_fail, self.prefix_cancel = costs, fill_fail, prefix_cancel
        self.fills = []
        self.fill_batch = []                       # index into compliance.log for each fill (-1 = no approval)
        self.stats = dict(orders=0, partial=0, unfilled=0, cancelled=0, limit_capped=0, venue_fail=0)

    def _rng(self, cid):
        if not self.per_account_rng:
            return self.rng
        if cid not in self.rngs:
            self.rngs[cid] = np.random.default_rng([self.seed, 20_000, cid])
        return self.rngs[cid]

    def execute(self, acct: Account, batch, approval, ctx):
        if self.require_approval and not self.compliance.consume(approval, acct, ctx, batch):
            raise UnapprovedBatch(f"account {acct.cid} day {ctx.day}: batch not approved by compliance")
        rng = self._rng(acct.cid)
        log_ix = len(self.compliance.log) - 1 if self.require_approval else -1
        sigma = np.sqrt(np.maximum(np.diag(ctx.cov), 0) / 252) if self.costs == "impact" else None
        adv = ctx.adv_()
        bought = sold = 0.0
        rem = []                                   # unfilled remainder (returned so the caller may re-gate it)
        for k, (i, q) in enumerate(batch):
            self.stats["orders"] += 1
            n, p = abs(q), ctx.prices[i]
            if self.costs == "uniform":
                f, slip = n, rng.uniform(0, SLIP[i])
            else:   # marketable limit at p*(1 +- cap): fill the largest size whose modelled cost fits under the cap
                imp = IMPACT_Y * sigma[i]
                room = SLIP[i] - HALF_SPREAD[i]
                fmax = n if imp <= 0 else int(np.floor((room / imp) ** 2 * adv[i] / p))
                f = min(n, max(fmax, 0))
                self.stats["limit_capped"] += f < n
                slip = min(SLIP[i], HALF_SPREAD[i] + imp * np.sqrt(f * p / adv[i]) * rng.uniform(0.5, 1.5))
            if self.fill_fail and rng.random() < self.fill_fail:
                f = int(f * rng.uniform(0, 1))
                self.stats["venue_fail"] += 1
            if f > 0:
                qf = f if q > 0 else -f
                px = p * (1 + slip if q > 0 else 1 - slip)
                if qf > 0:
                    acct.avg_cost[i] = (acct.shares[i] * acct.avg_cost[i] + qf * px) / (acct.shares[i] + qf)
                    bought += qf * px
                    if acct.lots is not None:
                        acct.lots.buy(i, qf, px, ctx.day, acct.mandate.taxable)
                else:
                    loss = (acct.lots.sell(i, f, px, ctx.day, acct.mandate.taxable) < 0 if acct.lots is not None
                            else px < acct.avg_cost[i])
                    if loss:
                        acct.last_loss_sale[i] = ctx.day
                    sold += f * px
                acct.shares[i] += qf
                if acct.shares[i] == 0:
                    acct.avg_cost[i] = 0.0
                acct.cash -= qf * px
                self.fills.append((ctx.day, acct.cid, i, qf, px))
                self.fill_batch.append(log_ix)
            if f < n:
                self.stats["partial" if f > 0 else "unfilled"] += 1
                rem.append((i, (n - f) * (1 if q > 0 else -1)))
                if self.prefix_cancel:
                    self.stats["cancelled"] += len(batch) - k - 1
                    rem += list(batch[k + 1:])
                    break
        acct.trades.append((ctx.day, bought, sold))
        return tuple(rem)
